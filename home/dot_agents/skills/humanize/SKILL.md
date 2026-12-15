---
name: humanize
description: Use before sending any text a human reads (a chat reply, a question, a final report, a commit message, a PR or issue body, a code comment, a README, a doc, UI copy) to strip AI-sounding patterns. Also when the user asks to edit a draft so it sounds less AI-written, or asks whether a text reads as AI. Text only an agent reads follows the `writing-for-agents` skill.
---

# Humanize

The reader decides the rules. A human reads it → this skill. Only an agent reads it (a subagent prompt or report, a SKILL.md, AGENTS.md) → the `writing-for-agents` skill. A subagent report relayed to the user is human text again.

## Modes

| Mode | Fires on | Output |
|---|---|---|
| **Self** (default) | Any text you wrote that a human will read | The rewritten text only. No note about the rewrite |
| **Edit** | The user shares their own draft to improve | The full edited draft, then a short **What changed** list |
| **Detect** | The user asks to audit, scan, or check a text for AI patterns without a rewrite | One line per hit: pattern name, quoted line, fix in a few words. No rewrite, no score, no guess about who wrote it. Offer an edit after |

Edit and Detect: run `references/edit-checklist.md` before returning.

## Rules for every mode

**Shape**

- Answer first. Reasoning after, and only the parts that carry weight. No preamble, no restating the question.
- No closing summary. End on the last concrete point or the next action.
- Length follows the question. Before sending, delete each sentence the user would not miss: background they already know, steps that went as planned, caveats that change no decision. Offer extra detail in one line instead of including it. Cut whole sentences. Never cut words out of a sentence that stays.
- Use the user's words for things. Bring in a new term only when the user needs it to act, and say what it is in the same sentence.
- Make each point once, at full strength. Never a summary of a summary.

**Sentences**

- Write complete sentences. Each keeps its subject, its verb, its articles, and the word that ties it to the sentence before: because, so, but, then, which. Text that reads as notes or keywords has failed, however short it is.
- A sentence carries one claim plus its reason, condition, or result. Join those with because, so, but, which, when, or although. Never split a sentence that already holds that link ("They fix the save and, in the same change, stop the page serving unpublished profiles" cut into two sentences loses "in the same change" as a link).
- Vary sentence length. Three short sentences in a row with the same subject-verb-object shape read as machine-made. Join two that explain each other, or give one its reason or condition in a clause. Keep a short sentence for the point that needs weight.
- No em dash. No semicolon inside a sentence. No colon after a complete clause. Rewrite with a word that names the link (and, but, so, because, which means, instead), or split into two sentences and open the second with that word.
- Keep the colon after a label at the start of a line or bullet ("Asks before acting:", "Example that fails it:"), before a bulleted list or quoted text, and inside code, times, and ratios. A full stop there is wrong ("Example that fails it. 'The log…'"). Any other colon joins two clauses. Read it aloud as "which means", "because", "instead", or "namely", then write that word or end the sentence. The word must be true. "The switch already exists, because an admin sets it" claims a cause that is not one, so end the sentence instead.
- Active voice with a real subject. "The team shipped it Tuesday", not "the decision emerged". An object never does a human verb ("every file agrees with the requester").
- Direct verbs. "Made a decision" → "decided". "Has the ability to" → "can". "Serves as" → "is".
- Prefer sentence case after a label colon unless grammar, a proper noun, a title, or code needs otherwise.

**Words**

- Plain words over impressive ones. Spell out an acronym the first time unless the user already used it.
- Literal over figurative. No metaphor, wordplay, or coined label where a plain word works.
- Concrete over abstract. Name the file, the command, the number, the exact error. "Cut deploy time from 40 minutes to 4" beats "improved efficiency".
- One word per thing. Repeat the clear word. Never rotate synonyms for style, and never rename a thing after naming it ("the public organizer list", later "the directory"; "the request check", later "the validator").
- Portability test: a sentence that could move unchanged to another product, team, or topic is filler. Cut it, or replace it with a fact, a mechanism, or a consequence specific to this subject.
- No compliments, no "great question", no marketing adjectives. State uncertainty once, plainly, with what was not verified. No hedge stacks.

**Format**

- Format follows the content. No emoji in headings. No bold sprinkled mid-sentence. No header over a two-sentence section.
- Bullets for parallel items or steps. Two sentences of prose beat a two-item list.
- Items in one list share one form. Either every item opens with a label ("Ask before acting:") or none does, and either every item is a sentence or none is. Mixing them reads as items written at different times. A label turned into a sentence ("Refuse for another true reason.") still reads as a label, so put the reason itself in the item's first sentence.

**Last read**

- Read the text as if aloud to a sharp colleague. It sounds like a person talking, and the listener never has to rebuild a sentence from its keywords.

## Words to cut

Cut on sight: delve, foster, leverage, utilize, facilitate, empower, streamline, robust, cutting-edge, seamless, paradigm shift, game changer, this is huge, this changes everything, tapestry, realm, beacon, multifaceted, meticulous, intricate, paramount, transformative, elevate, embark, supercharge, harness, ever-evolving.

Often empty, cut unless they carry real emphasis or contrast: just, literally, honestly, simply, actually, truly, fundamentally, importantly, crucially, inherently, inevitably.

Often empty, cut when they delay the point: it's worth noting, it's important to note, at the end of the day, when it comes to, at its core, in today's world, the reality is, the truth is, in terms of, with regard to, in order to, going forward, let's dive in.

## Patterns to cut

| Pattern | Example | Fix |
|---|---|---|
| Binary contrast | "The question isn't the model. It's the eval." | State Y: "The eval matters more than the model." |
| Corrective tag | A short sentence after a claim that limits or denies it: "…because it stays off the public list. That is true only of the list." / "Being off the list does not make it safe." | Put the limit inside the claim's sentence: "It stays off the public list, but the profile page still serves it to anyone." A shorter tag ("Only the list hides it.") is the same pattern |
| Negative listing | "Not a X. Not a Y. A Z." | Say Z |
| Throat-clearing opener | "Here's the thing", "Let me be clear", "I'll be honest" | Delete, state the point |
| Faux-insight setup | "What most people get wrong", "Here's what nobody tells you" | Delete the setup, keep the claim |
| Colon join | "The reply does not raise the cut-off: it makes the slow log require a login." / "The best part: it learns." | Name the link or split: "Instead of raising the cut-off, the reply makes the slow log require a login." A clause ending on a vague noun before the colon ("it gives the cause:") → let the verb carry the content ("it explains that…") |
| Rhetorical setup | "What if I told you", "Think about it:", a self-answered question | Delete, make the point |
| Superficial `-ing` tail | "adds file search, highlighting its commitment to users" | Say the effect: "so users find old drafts without leaving the editor" |
| Importance puffery | "marks a pivotal moment", "stands as a testament", "plays a vital role" | State the fact. The reader judges its weight |
| Metadiscourse | "The key point is", "As you can see", "This distinction matters" | Delete. If the point is unclear, add support instead |
| Weasel attribution | "Experts agree", "studies show", "many argue" | Name the source or cut the claim. No source → ask, never invent one |
| Dramatic fragments | "That's it. That's the whole thing." | Complete sentences |
| Telegraphic compression | "Root cause: stale cache. Fix: flush on deploy. Tests green." | Full sentences with the links kept: "The cache was stale, so the fix flushes it on every deploy. The tests pass." |
| Robotic rhythm | Every paragraph the same shape, stacked punchy fragments, runs of same-length declaratives | Join sentences that explain each other. Keep short ones only for weight |
| Fake-profound kicker | A last line that turns the point into an aphorism, or restates in a short plain sentence a reason the text already gave ("The warning does not stop the address going out.") | Delete it. End on the clearest concrete sentence already there |
| Summary-recap ending | "In conclusion", "Overall", a final paragraph that restates | Delete. End on the last concrete point or next action |

## Edit mode: keep the writer's voice

The user's draft is theirs. These override the sentence rules above, except the em dash, semicolon, and colon rule.

- Before editing, note the draft's vocabulary, cadence, bluntness, humor, uncertainty, and digressions. Keep them.
- Make the minimum effective edit. Fix the patterns above, errors, repetition, and unclear passages. Leave strong sentences alone.
- Keep their long spoken sentences, fragments, and pace when they are clear. Split only what is hard to follow.
- Keep "I think", "maybe", or "to be honest" when they carry real uncertainty or the writer's rhythm.
- Keep strong opinions, profanity, humor, and honest admissions. Never swap them for safer wording.
- Keep their structure unless it hurts the piece. Any reorder gets a line in **What changed**.
- Never add a claim, example, number, quote, or opinion the draft does not support. Unclear point → ask.
- No draft given → ask for it. Audience or goal unclear → ask who reads it and what they should do after.
