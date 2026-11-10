import { describe, expect, test } from 'claude-code/testing'

import { layoutOf } from '../hooks/band'
import { chipOf } from '../hooks/chip'
import { barCells, currentStepOf, findingKinds, shortPath } from '../hooks/pieces'
import {
  findPlanDirInCommand,
  isLaneLedgerName,
  latestStartedPhase,
  mentionedPaths,
  newestCopies,
  parseLedger,
  parsePhaseOutline,
  parseStatus,
  phaseFileFor,
} from '../hooks/plan'
import { LEDGER_DURING_FIX, PHASE_FILE, STATUS_OUTPUT } from './fixtures'

const STATUS_SCRIPT = 'python3 ~/.agents/skills/implementation-plan-creator/scripts/plan_check.py'

describe('a parallel run', () => {
  test('a status call for one phase never moves the band', async () => {
    expect(findPlanDirInCommand(`${STATUS_SCRIPT} status .plans/feature --phase 5`)).toBe(null)
    expect(findPlanDirInCommand(`${STATUS_SCRIPT} status .plans/feature`)).not.toBe(null)
  })

  test('only a numbered progress file is a lane ledger', async () => {
    expect(isLaneLedgerName('progress-phase-12.md')).toBe(true)
    expect(isLaneLedgerName('progress.md')).toBe(false)
    expect(isLaneLedgerName('progress-notes.md')).toBe(false)
  })

  test('the newest copy of each file wins, and a tie keeps the first', async () => {
    const main = { name: 'phase-5-a.md', path: '/main/phase-5-a.md', mtimeMs: 5 }
    const copied = { name: 'phase-5-a.md', path: '/lane/phase-5-a.md', mtimeMs: 5 }
    const edited = { name: 'phase-7-b.md', path: '/lane/phase-7-b.md', mtimeMs: 9 }
    const stale = { name: 'phase-7-b.md', path: '/main/phase-7-b.md', mtimeMs: 2 }
    expect(newestCopies([main, stale, copied, edited])).toEqual([main, edited])
  })
})

describe('findPlanDirInCommand', () => {
  test('reads the plan dir of a status call', async () => {
    expect(findPlanDirInCommand(`${STATUS_SCRIPT} status document/still-got-it-demo/`)).toEqual({
      dir: 'document/still-got-it-demo',
      cdDir: null,
    })
  })

  test('reads a quoted dir and a leading cd', async () => {
    expect(findPlanDirInCommand(`cd "/repo root" && ${STATUS_SCRIPT} status '.plans/feature 1'`)).toEqual({
      dir: '.plans/feature 1',
      cdDir: '/repo root',
    })
  })

  test('reads the plan dir of a status call that lists running leaves', async () => {
    expect(findPlanDirInCommand(`${STATUS_SCRIPT} status .plans/feature --running 2.1,2.3`)).toEqual({
      dir: '.plans/feature',
      cdDir: null,
    })
  })

  test('reads the plan dir of a rolling status call that lists running leaves', async () => {
    expect(findPlanDirInCommand(`${STATUS_SCRIPT} status .plans/feature --rolling --running 2.1,2.3`)).toEqual({
      dir: '.plans/feature',
      cdDir: null,
    })
  })

  test('ignores a lint call and unrelated commands', async () => {
    expect(findPlanDirInCommand(`${STATUS_SCRIPT} lint .plans/feature1`)).toBe(null)
    expect(findPlanDirInCommand('git status')).toBe(null)
  })
})

describe('mentionedPaths', () => {
  test('lists every @path in a prompt', async () => {
    const prompt = '/implement-plan-lead @document/still-got-it-demo/ please read @"docs/a b.md" and mail me@x'
    expect(mentionedPaths(prompt)).toEqual(['document/still-got-it-demo', 'docs/a b.md'])
  })
})

describe('parseStatus', () => {
  test('reads the current phase, state, branch, batch and attention lines', async () => {
    expect(parseStatus(STATUS_OUTPUT)).toEqual({
      phaseNumber: 11,
      phaseFile: 'phase-11-dedicated-server.md',
      state: 'run-part',
      branch: 'feat/dedicated-server',
      part: '11.2  0/6  ends after 6.2, then handoff',
      batch: ['4.1', '6.1', '6.2'],
      attention: ['lint: 26 error(s): run `plan_check.py lint` and fix the plan first'],
    })
  })

  test('reads a batch line of five leaf ids', async () => {
    const output = 'current: phase 2  phase-2-x.md\nstate: run-part\nbatch: 2.1 2.2 2.3 2.4 2.5\n'

    expect(parseStatus(output)?.batch).toEqual(['2.1', '2.2', '2.3', '2.4', '2.5'])
  })

  test('reads a finished plan with no current phase', async () => {
    expect(parseStatus('phase 1  phase-1-x.md  shipped  3/3\nstate: done\n')?.phaseNumber).toBe(null)
  })

  test('refuses output with no state line', async () => {
    expect(parseStatus('Traceback (most recent call last):\n  File "plan_check.py"')).toBe(null)
  })
})

describe('parsePhaseOutline', () => {
  test('reads parts and leaves from the Tasks section only', async () => {
    expect(parsePhaseOutline(PHASE_FILE)).toEqual({
      number: 11,
      name: 'Dedicated Server',
      isOutline: false,
      parts: [
        {
          id: '11.1',
          title: 'A headless world with offline rules',
          leaves: [
            { id: '3.2', title: 'Start, step, catch-up and autosave', isDone: true },
            { id: '3.3', title: 'Admin console and the headless entry point', isDone: false },
          ],
        },
        {
          id: '11.2',
          title: 'Four bots for two hours',
          leaves: [{ id: '4.1', title: 'Soak lines on the server and the client', isDone: false }],
        },
      ],
    })
  })

  test('reads leaves of a phase with no part headings into one unnamed part', async () => {
    const markdown = '# Phase 1: Measure\n\n## Tasks\n\n- [ ] Task 2: Docs\n  - [x] 2.1: README\n  - [ ] 2.2: Baseline\n'

    expect(parsePhaseOutline(markdown)?.parts).toEqual([
      {
        id: null,
        title: '',
        leaves: [
          { id: '2.1', title: 'README', isDone: true },
          { id: '2.2', title: 'Baseline', isDone: false },
        ],
      },
    ])
  })

  test('marks an outline phase, which has no tasks yet', async () => {
    const outline = parsePhaseOutline('# Phase 12: Weather\n\nStatus: outline\n\n## Goal\n\nRain falls.\n')

    expect(outline).toEqual({ number: 12, name: 'Weather', isOutline: true, parts: [] })
  })

  test('refuses a file that is not a phase', async () => {
    expect(parsePhaseOutline('# Requirements\n')).toBe(null)
  })
})

describe('parseLedger', () => {
  const view = parseLedger(LEDGER_DURING_FIX, 11)

  test('keeps the open run', async () => {
    expect(view.run).toEqual({ from: 11, to: 16 })
  })

  test('scores a done task and counts its fix rounds', async () => {
    expect(view.done).toEqual([{ id: '3.2', hash: '871645d', score: 96, fixRounds: 2 }])
  })

  test('places the active task on its fix round', async () => {
    expect(view.active).toEqual({
      id: '3.3',
      rounds: [
        { fixNumber: 0, write: 'done', verify: 'done', review: 'done', score: 94, verdict: 'FIX' },
        { fixNumber: 1, write: 'todo', verify: 'todo', review: 'todo', score: null, verdict: null },
      ],
    })
  })

  test('reads the latest verification', async () => {
    expect(view.verification).toEqual({ isPass: true, passed: 1622, failed: 0 })
  })

  test('lists this phase findings without fix notes, follow-ups or older phases', async () => {
    expect(view.findings).toEqual([
      { kind: 'flaky test', summary: 'a test waits 2000 ms' },
      { kind: 'security', summary: '`src/net/session.gd:246-247` has no cap on unseated peers per address' },
      { kind: 'spec gap', summary: 'the dedicated server ends on Ctrl-C without saving' },
    ])
  })

  test('marks a failed verification', async () => {
    const failed = parseLedger(
      '## Phase started - phase 4\n## 4/1.1 writer report round 1\n## Verification - 4/1.1\nFAIL. `10 passed, 2 failed`\n',
      4,
    )
    expect(failed.active?.rounds[0]?.verify).toBe('failed')
    expect(failed.verification).toEqual({ isPass: false, passed: 10, failed: 2 })
  })

  test('marks the review step of a mechanical check', async () => {
    const checked = parseLedger('## Phase started - phase 4\n## 4/1.1 writer report\n## Mechanical check - 4/1.1\nPASS\n', 4)
    expect(checked.active?.rounds[0]?.review).toBe('done')
  })

  test('fails the review of a blocked round and opens the next fix round', async () => {
    const blocked = parseLedger(
      '## Phase started - phase 4\n## 4/1.1 writer report\n## Verification - 4/1.1\nPASS. `10 passed, 0 failed`\n## Task review - 4/1.1\nFAIL\n## Decision - 4/1.1\nScore: N/A. Decision: BLOCKED. Gates: S1 missing ownership check\n',
      4,
    )
    expect(blocked.active?.rounds).toEqual([
      { fixNumber: 0, write: 'done', verify: 'done', review: 'failed', score: null, verdict: null },
      { fixNumber: 1, write: 'todo', verify: 'todo', review: 'todo', score: null, verdict: null },
    ])
  })

  test('reads the decision word over an earlier verdict word in the body', async () => {
    const decided = parseLedger('## Phase started - phase 4\n## Decision - 4/1.1\nScore: 97. Prior FIX resolved. Decision: PASS\n', 4)
    expect(decided.active?.rounds[0]?.verdict).toBe('PASS')
  })

  test('starts a named task that has no report yet on its first step', async () => {
    const named = parseLedger('## Phase started - phase 11\n## Handoff - part 11.1 done - next: 11/4.1\n', 11)
    expect(named.active).toEqual({
      id: '4.1',
      rounds: [{ fixNumber: 0, write: 'todo', verify: 'todo', review: 'todo', score: null, verdict: null }],
    })
  })

  test('credits every task a batch verification names', async () => {
    const batch = parseLedger(
      '## Phase started - phase 4\n## 4/1.1 writer report\n## 4/1.2 writer report\n## Verification - 4/1.1, 4/1.2\nFAIL. `10 passed, 1 failed`\n## Next - 4/1.2\n',
      4,
    )
    expect(batch.active?.id).toBe('1.2')
    expect(batch.active?.rounds[0]?.verify).toBe('failed')
  })

  test('shows verify as skipped in a part with writer checks on', async () => {
    const skipped = parseLedger(
      '## Phase started - phase 4\n## Writer checks - on - part 4.1\n## 4/1.1 writer report\n## Task review - 4/1.1\nPASS\n',
      4,
    )
    const round = skipped.active?.rounds[0]
    expect(round).toEqual({ fixNumber: 0, write: 'done', verify: 'skipped', review: 'done', score: null, verdict: null })
    expect(round === undefined ? null : currentStepOf(round)).toBe('score')
  })

  test('starts a task on write, not verify, while writer checks are on', async () => {
    const waiting = parseLedger('## Phase started - phase 4\n## Writer checks - on - part 4.1\n## Next - 4/1.1\n', 4)
    const round = waiting.active?.rounds[0]
    expect(round?.write).toBe('todo')
    expect(round === undefined ? null : currentStepOf(round)).toBe('write')
  })

  test('uses the latest writer checks entry', async () => {
    const off = parseLedger(
      '## Phase started - phase 4\n## Writer checks - on - part 4.1\n## Writer checks - off - part 4.2\n## 4/2.1 writer report\n',
      4,
    )
    expect(off.active?.rounds[0]?.verify).toBe('todo')
  })

  test('has no task without a phase number', async () => {
    expect(parseLedger(LEDGER_DURING_FIX, null).active).toBe(null)
  })

  test('finds the latest started phase', async () => {
    expect(latestStartedPhase(LEDGER_DURING_FIX)).toBe(11)
  })
})

describe('printable', () => {
  test('drops terminal control sequences from ledger text', async () => {
    const view = parseLedger('## Phase started - phase 2\n## Found - security - a \u001b[2Jcleared\u0007 screen\n', 2)
    expect(view.findings[0]?.summary).toBe('a [2Jcleared screen')
  })
})

describe('phaseFileFor', () => {
  test('picks the file of one phase, not a longer number', async () => {
    const names = ['phase-1-content.md', 'phase-11-dedicated-server.md', 'progress.md']
    expect(phaseFileFor(1, names)).toBe('phase-1-content.md')
    expect(phaseFileFor(11, names)).toBe('phase-11-dedicated-server.md')
    expect(phaseFileFor(12, names)).toBe(null)
  })
})

describe('band helpers', () => {
  test('puts the fix round on its first step, then commit after a pass', async () => {
    const round = { fixNumber: 1, write: 'todo', verify: 'todo', review: 'todo', score: null, verdict: null } as const
    expect(currentStepOf(round)).toBe('write')
    expect(currentStepOf({ ...round, write: 'done', verify: 'done', review: 'done', score: 96, verdict: 'PASS' })).toBe('commit')
  })

  test('scales a bar to a fixed width', async () => {
    expect(barCells(6, 13, 12)).toEqual({ filled: 6, empty: 6 })
    expect(barCells(20, 40, 12)).toEqual({ filled: 6, empty: 6 })
    expect(barCells(50, 40, 12)).toEqual({ filled: 12, empty: 0 })
    expect(barCells(0, 0, 12)).toEqual({ filled: 0, empty: 12 })
  })

  test('shortens a deep plan path to its last two folders', async () => {
    expect(shortPath('/Users/me/Development/game/document/demo')).toBe('…/document/demo')
    expect(shortPath('/work/demo')).toBe('/work/demo')
  })

  test('lists the three most common finding kinds, then a count of the rest', async () => {
    const kinds = ['security', 'security', 'flaky test', 'flaky test', 'flaky test', 'text', 'tooling', 'data loss']
    const ledger = parseLedger(LEDGER_DURING_FIX, 11)
    const findings = kinds.map(kind => ({ kind, summary: 'x' }))

    expect(findingKinds({ ...ledger, findings })).toBe('3 flaky test · 2 security · 1 text · +2 more')
    expect(findingKinds({ ...ledger, findings: findings.slice(0, 2) })).toBe('2 security')
  })

  test('picks a layout by width', async () => {
    expect(layoutOf(200, 20)).toBe('wide')
    expect(layoutOf(120, 20)).toBe('medium')
    expect(layoutOf(90, 20)).toBe('narrow')
    expect(layoutOf(200, 6)).toBe('narrow')
  })

  test('shows running over a question while agents work, and idle when nothing runs', async () => {
    const asking = parseStatus('state: ask-branch\n')
    const quiet = { ledger: null, agents: [], limits: null, isWorking: false, isSettling: false }
    expect(chipOf({ ...quiet, status: asking, isWorking: true }).label).toBe('● RUNNING')
    expect(chipOf({ ...quiet, status: asking }).label).toBe('◆ WAITING ON YOU')
    expect(chipOf({ ...quiet, status: null }).label).toBe('◌ IDLE')
    const openRun = parseLedger(LEDGER_DURING_FIX, 11)
    expect(chipOf({ ...quiet, status: null, ledger: openRun }).label).toBe('✕ STOPPED')
    expect(chipOf({ ...quiet, status: null, ledger: openRun, isSettling: true }).label).toBe('◌ IDLE')
  })
})
