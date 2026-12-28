'use strict';
const byId = id => document.getElementById(id);
const buttons = [...document.querySelectorAll('#choices button')];
const score = value => value.toFixed(3);
const change = (before, after) => score(before) + ' → ' + score(after);

function el(tag, text) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}

function table(headers, rows) {
  const grid = el('table');
  const heading = grid.createTHead().insertRow();
  for (const label of headers) heading.append(el('th', label));
  const body = grid.createTBody();
  for (const values of rows) {
    const row = body.insertRow();
    values.forEach((value, i) => {
      const cell = row.insertCell();
      cell.dataset.label = headers[i];
      cell.textContent = value;
    });
  }
  return grid;
}

function render(run) {
  const {agents, attempts, events, receipt_count} = run.state;
  const names = new Map(agents.map(agent => [agent.id, agent.name]));
  const name = id => names.get(id) || id;
  const last = attempts[attempts.length - 1];
  const audits = events.filter(event => event.action === 'AUDIT');
  const first = attempts[0];
  const isNormal = run.scenario === 'normal';
  // The normal run has one audit per class. Attack scores cover only the attack.
  const trust = isNormal
    ? change(audits[0].detail.score_before, audits[audits.length - 1].detail.score_after)
    : change(run.score_before, run.score_after_attack ?? run.score_after);
  const stats = el('div');
  stats.className = 'stats';
  for (const [label, value] of [
    [run.scenario === 'bad-work' ? 'Penalized vendor' : 'Vendor', run.provider || name(first.provider)],
    ['Auditor', name(last.auditor)],
    [isNormal ? 'Trust across six tasks' : 'Trust during test', trust]
  ]) {
    const box = el('div');
    box.append(el('small', label), el('b', value));
    stats.append(box);
  }

  let message, grid;
  switch (run.scenario) {
    case 'normal':
      message = run.datasets.filter(d => d.receipt_signature_verified).length +
        ' of ' + run.datasets.length + ' receipt signatures verified.';
      grid = table(['Class', 'Weakest skill', 'Mastery', 'Vendor', 'Verdict'],
        run.datasets.map((d, i) => {
          const m = d.mastery.find(item => item.skill === d.skill);
          return [d.dataset, d.skill.replaceAll('_', ' '), m.mastered + '/' + m.total,
                  d.provider, attempts[i].state];
        }));
      break;
    case 'impersonation':
      message = 'The attack score is measured before the legitimate submission is audited.';
      grid = table(['Submission', 'Decision'], [
        ['Forged identity', run.spoof.code], ['Replayed message', run.replay.code],
        ['Legitimate result', run.legitimate_completion.receipt.verdict]
      ]);
      break;
    case 'fake-reviews':
      message = run.rejected + ' of ' + run.submitted + ' unearned reviews rejected.';
      grid = table(['Rejection reason', 'Count'], Object.entries(run.decision_counts));
      break;
    case 'bad-work':
      message = 'Final task status after rediscovery: ' + run.final_status;
      grid = table(['Vendor', 'Verdict', 'Audit findings', 'Trust'], run.failover.map(item =>
        [item.provider, item.receipt.verdict, item.receipt.reasons.join(', ') || 'None',
         change(item.log.score_before, item.log.score_after)]));
      break;
    case 'human-stop':
      message = 'Cancellation simulation completed. Receipts issued: ' + receipt_count + '.';
      grid = table(['Action', 'Gateway response'], [
        ['Human STOP', run.stop.code], ['Late result', run.late_result.code],
        ['Redispatch', run.redispatch.code]
      ]);
      break;
  }
  byId('summary').replaceChildren(el('p', message), stats, grid);
  byId('count').textContent = '(' + events.length + ')';
  const stream = byId('events');
  stream.replaceChildren();
  for (const e of [...events].reverse()) {
    const entry = el('div', '#' + e.seq + '  ' + name(e.actor) + ' · ' + e.action + ' → ' + e.decision);
    const detail = e.detail;
    if (detail.selected) {
      entry.append(el('small', detail.selected + ' · ' + detail.auditor + ' · ' + detail.basis));
    } else if (detail.verdict) {
      entry.append(el('small', detail.verdict + ' · Trust ' +
        change(detail.score_before, detail.score_after) + ' ' + detail.errors.join(', ')));
    } else if (Object.keys(detail).length) {
      entry.append(el('small', JSON.stringify(detail)));
    }
    stream.append(entry);
  }
  byId('payload').textContent = JSON.stringify(run, null, 2);
  byId('download').onclick = () => {
    const link = el('a');
    link.href = URL.createObjectURL(new Blob([byId('payload').textContent], {type:'application/json'}));
    link.download = 'veridistrict-' + run.scenario + '.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  byId('evidence').hidden = false;
  stream.scrollTop = 0;
}

async function runScenario(button, clicked) {
  const status = byId('status');
  const scenario = button.dataset.name;
  for (const b of buttons) {
    b.disabled = true;
    b.setAttribute('aria-pressed', String(b === button));
  }
  byId('heading').textContent = button.querySelector('b').textContent;
  byId('summary').replaceChildren();
  byId('evidence').hidden = true;
  byId('raw').open = false;
  status.className = '';
  status.textContent = 'Running…';
  if (clicked && matchMedia('(max-width: 850px)').matches) byId('results').scrollIntoView();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 20000);
  try {
    const response = await fetch('/api/scenario', {
      method: 'POST', headers: {'Content-Type':'application/json'},
      body: JSON.stringify({scenario}), signal: controller.signal
    });
    if (!response.ok) throw new Error();
    const data = await response.json();
    if (data.scenario !== scenario) throw new Error();
    render(data);
    status.textContent = data.pass ? 'PASS' : 'FAIL';
    status.className = data.pass ? '' : 'fail';
  } catch {
    status.textContent = 'Error';
    status.className = 'fail';
    byId('summary').textContent = 'Could not load the simulation. Select the scenario to try again.';
  } finally {
    clearTimeout(timer);
    for (const b of buttons) b.disabled = false;
  }
}

for (const button of buttons) button.onclick = () => runScenario(button, true);
for (const button of document.querySelectorAll('[data-copy]')) {
  button.onclick = async () => {
    const source = byId(button.dataset.copy);
    try {
      await navigator.clipboard.writeText(source.textContent);
      button.textContent = 'Copied';
    } catch {
      const range = document.createRange();
      range.selectNodeContents(source);
      window.getSelection().removeAllRanges();
      window.getSelection().addRange(range);
      button.textContent = 'Select & copy';
    }
    setTimeout(() => {button.textContent = 'Copy';}, 1800);
  };
}
runScenario(buttons[0], false);
