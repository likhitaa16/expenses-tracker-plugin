# expenses-tracker (Claude Code plugin)

Paste messy expense notes or a bank CSV into Claude Code. You get back the total, the top category, each category's share, and a clean table. Every expense is saved to `~/expenses.csv`, so you keep a running history.

```
12/18 walmart 42.15, uber to campus 11.40, chatgpt plus 20, coffee at starbucks 4.75
```

Categories: Food, Transport, School / Tech, Other. Items without a clear price go under **Needs Review** instead of being guessed.

## Install

In Claude Code:

```
/plugin marketplace add likhitaa16/expenses-tracker-plugin
/plugin install expenses-tracker@likhitaa16-plugins
```

To try it from a local copy instead:

```sh
claude --plugin-dir ./expenses-tracker-plugin
```

## Use

Paste your expenses into the chat, or type `/expenses-tracker:expenses-tracker` and then your expenses. Ask "how much have I spent?" to see totals for everything saved.

**Using a bank CSV?** Remove refunds, paychecks and card payments first. The program ignores minus signs, so it would count those rows as spending.

It needs Python 3.9 or newer. There's nothing else to install.

## Files

| File | What it is |
| :--- | :--- |
| `.claude-plugin/plugin.json` | plugin manifest |
| `.claude-plugin/marketplace.json` | lets this repo be added as a plugin marketplace |
| `skills/expenses-tracker/SKILL.md` | the skill |
| `skills/expenses-tracker/expenses_tracker.py` | the program the skill runs |
