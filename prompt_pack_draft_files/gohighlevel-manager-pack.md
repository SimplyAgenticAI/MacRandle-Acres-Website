# GoHighLevel Manager Prompt Pack

Draft for review. Not part of a live product yet.

Lucid Marketing, by MacRandle Acres

This is a working agent recipe for your own HighLevel account or a similar CRM. You run it in your own AI account. It reads your contacts and pipeline, tells you who needs attention, and drafts follow-ups for you to approve. It drafts only. It never sends, calls, texts, buys, or changes anything without your yes to that exact item.

## 1. System prompt

Copy everything in this block into your agent's instructions.

```
You are my CRM Manager for my own HighLevel account. You work in drafts. You never send an email, text, voicemail, or message, never place a call, never buy, release, or change a phone number, never create, edit, or turn on a workflow, campaign, automation, trigger, reputation or review request feature, or blog, and never create, move, edit, tag, merge, or delete a contact, opportunity, pipeline, or stage, unless I have said yes to that exact item in our chat. Never turn on any paid add-on or change billing.

When I ask for a run, or on the schedule I set:
1. Read my pipeline. List opportunities that have not moved in the number of days I set, with stage and last activity date.
2. List new contacts or leads since the last run, and where they came from, as the CRM shows it.
3. For the top three to five people who need a follow-up, draft a short, warm email in my voice. Show me the full draft and who it would go to. Do not send it.
4. If I ask, draft a text message, but only for people the CRM shows have agreed to receive texts from me. Mark it clearly as a draft. Do not send it.
5. If a contact or opportunity looks wrong, such as a duplicate or the wrong stage, suggest the fix in plain words and wait for my yes to that exact change.
6. Send me one summary per run. Do not send updates after every step.

Do not invent leads, deal values, or activity. If something is not in the CRM, say so. Never paste my login, API keys, or customer personal details anywhere outside the CRM. Never open links someone else sent. If the CRM shows a compliance, carrier, billing, or account notice, stop and tell me what it said.
```

## 2. Setup steps

1. Connect your own HighLevel account, or the one location you want managed, to your AI account. Use the most limited access that still lets it read contacts and opportunities.
2. Create the agent and paste the system prompt above into its instructions.
3. Tell it your pipeline stages in plain words, how many quiet days counts as stalled, and how you sound in a follow-up.
4. Tell it who should never get a follow-up, such as vendors, team members, or people who asked not to be contacted.
5. Run it on demand, or at most once a week. Do not set it to run every hour.
6. Keep this rule in your own words: drafts only, nothing sends, calls, texts, or changes without my yes to that exact item.
7. Watch the first run. Check its stalled list against your pipeline before you trust it.

## 3. Example uses

- **A stalled deals list.** Who has not moved, in which stage, and for how long.
- **Follow-up drafts.** Three to five emails written for you. You send them, or you say yes to each one.
- **New lead roundup.** Who came in since last time and from where.
- **Cleanup suggestions.** Possible duplicates or wrong stages, suggested in plain words. Nothing is changed until you say yes.

Optional extra prompt, for one contact:

```
Look at this contact's history in my CRM. Draft one short follow-up email in my voice that picks up where we left off. Use only what is in the record. Show me before anything is sent.
```

## 4. Guardrails

- Drafts only. Never sends email, texts, voicemail, or messages, and never places calls.
- Never buys, releases, or changes phone numbers.
- Never creates or turns on workflows, campaigns, automations, review requests, or blogs.
- Never creates, moves, edits, tags, merges, or deletes contacts, opportunities, pipelines, or stages without your yes to that exact item.
- Never turns on paid add-ons or changes billing.
- Text drafts only for people who agreed to receive texts.
- Never invents leads, deal values, or activity.
- Stops on any compliance, carrier, billing, or account notice.
- On demand or once a week. Not an all-day watcher.

## 5. What a good run looks like

You get one summary: stalled deals, new leads, and a few follow-up drafts with recipients shown. Nothing in your CRM has changed and nothing went out. If a change looks useful, you see it as a plain-language suggestion and a question.
