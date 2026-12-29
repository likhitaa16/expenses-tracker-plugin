---
name: expenses-tracker
description: Expense tracker that runs a bundled program to categorize spending (Food, Transport, School / Tech, Other), total it with category percentages, and save it to a running history. ALWAYS use this skill whenever I list things I spent money on (even a short list like "coffee 5, gas 40"), paste expense notes, receipts or a CSV of transactions, or ask how much I've spent. Don't tally expenses yourself without it.
---

# Skill Name
expenses-tracker

## Overview
Tracks expenses based on CSV data or what I tell it myself that I spent. It puts them into categories, gives a total and each category's share of it, and keeps a history of everything I've logged.

## When to Use
Use when I give it expenses that I made and want the total of how much I spent and what I spent it for. Have everything I've ever said I spent stored with the date I said I spent it.

## Instructions
Whenever I give raw expense notes, receipts, or CSV rows, clean it up using these steps:

1. Get the **date**, **place/vendor**, **amount**, and a quick **category** for each item.
   - If the date isn't listed, note it as `n/a`.
2. Sort each item into one of these buckets:
   - `Food` (groceries, coffee, eating out)
   - `Transport` (gas, parking, Uber)
   - `School / Tech` (software, subscriptions, supplies)
   - `Other` (everything else)
3. Add up the total and figure out which category took the biggest hit.
4. Save every item with an amount to `~/expenses.csv` in my home folder (create it with the header `date,vendor,category,amount,logged_on` if it doesn't exist). Append new rows and never overwrite old ones. `logged_on` is today's date, so items with a date of `n/a` still show when I told you about them.
5. Give a percentage of the total for each category.

## Using the Program
The program `expenses_tracker.py` sits in this skill's folder (the base directory shown when the skill loads). It follows these steps, so run it with what I give you, then show me what it prints.

Always pass `--ledger ~/expenses.csv`, so my history is kept in my home folder. Without it the history would be saved inside the plugin, where an update could wipe it.

- **Notes I type or paste:** pass them through a quoted heredoc, exactly as I wrote them:
  ```sh
  python3 <skill folder>/expenses_tracker.py --ledger ~/expenses.csv <<'EOF'
  12/18 walmart 42.15, uber 11.40, coffee at starbucks $4.75
  EOF
  ```
  Don't put the notes in double quotes on the command line. The shell turns `$4.75` into `.75`, and that item ends up under Needs Review instead of in the total. The `<<'EOF'` form keeps `$` signs and apostrophes as they are.
- **A file:** `python3 <skill folder>/expenses_tracker.py --ledger ~/expenses.csv path/to/file.csv`
- **Everything saved so far:** `python3 <skill folder>/expenses_tracker.py --ledger ~/expenses.csv --history`
- **Just checking, or I say not to save:** add `--no-save`

The program saves to `~/expenses.csv` by itself, so don't add rows by hand too. Items under **Needs Review** aren't saved. Once I give the missing details, run the program again with just those items. If it puts something in the wrong category, tell me which store or word to add to `VENDORS` or `ITEM_KEYWORDS`. Don't edit the program inside the installed plugin, because an update would undo the change.

## Output Format
Keep it short and easy to skim:

**Total Spent:** $XX.XX
**Top Category:** [Category] ($XX.XX)

| Category | Amount | % of Total |
| :--- | :--- | :--- |
| Food | $X.XX | XX.X% |
| Transport | $X.XX | XX.X% |
| School / Tech | $X.XX | XX.X% |
| Other | $X.XX | XX.X% |

| Date | Vendor | Category | Amount |
| :--- | :--- | :--- | :--- |
| MM/DD | Name | Category | $X.XX |


## Examples

### Example 1: Messy notes
**Input:**
`12/18 walmart 42.15, uber to campus 11.40, chatgpt plus 20, coffee at starbucks 4.75`

**Output:**
**Total Spent:** $78.30  
**Top Category:** Food ($46.90)

| Category | Amount | % of Total |
| :--- | :--- | :--- |
| Food | $46.90 | 59.9% |
| Transport | $11.40 | 14.6% |
| School / Tech | $20.00 | 25.5% |
| Other | $0.00 | 0.0% |

| Date | Vendor | Category | Amount |
| :--- | :--- | :--- | :--- |
| 12/18 | Walmart | Food | $42.15 |
| n/a | Uber | Transport | $11.40 |
| n/a | ChatGPT Plus | School / Tech | $20.00 |
| n/a | Starbucks Coffee | Food | $4.75 |

### Example 2: Missing price / needs review
**Input:**
`12/20 Costco gas 31.20, notebook from target`

**Output:**
**Total Spent:** $31.20  
**Top Category:** Transport ($31.20)

| Category | Amount | % of Total |
| :--- | :--- | :--- |
| Food | $0.00 | 0.0% |
| Transport | $31.20 | 100.0% |
| School / Tech | $0.00 | 0.0% |
| Other | $0.00 | 0.0% |

| Date | Vendor | Category | Amount |
| :--- | :--- | :--- | :--- |
| 12/20 | Costco | Transport | $31.20 |

**Needs Review**
- `notebook from target` (missing amount)


## Notes
- Round dollar amounts to 2 decimal places.
- Double-check the math before printing the total.
- If an item is missing its price, has more than one number that could be the price, or doesn't say what it was for, list it at the bottom under **Needs Review** instead of guessing.
- A date applies only to the item it's written in. Other items in the same line get `n/a`.


