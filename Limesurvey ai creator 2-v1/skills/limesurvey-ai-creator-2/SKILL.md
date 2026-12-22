---
name: "limesurvey-ai-creator-2"
description: Create an importable LimeSurvey survey file (.lss) AND a readable Word questionnaire (.docx) from a plain-language request or from a list of questions the user pastes or uploads. Claude designs or cleans the questions itself and bundled Python scripts write and validate both files. Every question goes in its own group (its own page), answer options are numbered 1, 2, 3 ... and a "None" option always has code 99. No local model, no Ollama, no Groq or other API key, and no separate project is needed. Use this whenever the user asks to create, generate, draft, convert or build a survey, questionnaire, feedback form, poll, quiz or assessment for LimeSurvey, asks for a .lss or survey .docx file, wants survey questions in English, Hindi or another language, or mentions survey structure, question groups, Likert or array questions, even if they never say "skill" or "LimeSurvey".
license: MIT
---

# LimeSurvey generator (Claude Code): .lss + .docx

Turns any survey request into **two files**: a `.lss` that imports into LimeSurvey, and a `.docx` questionnaire
people can read, review and share. Both come from one JSON spec, so they always match.

**How it works:** you (Claude) design the survey and write it as a JSON spec. `scripts/build_all.py` builds the
`.lss` and the `.docx` and verifies them. Nothing else is required: **do not** look for a `survey_creator`
project, Ollama, Groq, `GROQ_API_KEY`, `.env` or `templates/blank.lss`, and never ask the user for an API key.

Only Python 3.8+ is needed (standard library only; no python-docx). Run `python`; if that fails try `python3`,
then `py -3` (Windows).

## The three house rules (always applied unless the user says otherwise)

1. **One question per group.** Every question is its own group, which LimeSurvey shows as its own page.
   (Opt out with `"settings": {"group_per_question": false}` only if the user asks for thematic groups.)
2. **Options are numbered 1, 2, 3 ...** The builder assigns the answer codes. Do not write `A1`, `A2` codes yourself.
3. **"None" is always code 99 and always last.** Write a None-style option (`None`, `None of the above`, `कोई नहीं`)
   or set `"none_option": true` and the builder adds it. Checkbox (`M`/`P`) questions get a None (99) automatically and
   it is made exclusive (ticking it clears the others). Opt out for one question with `"none_option": false`.

Because of rule 2 and 3, logic is easy and predictable: the 2nd option of `Q003` is `Q003 == "2"`; None is `Q003 == "99"`;
a ticked checkbox item is `Q004_2.NAOK == "Y"`.

## Where the scripts are

`scripts/` is inside the folder that contains this SKILL.md. Claude Code gives you that folder path when the skill loads.
If you do not have it, look in `.claude/skills/limesurvey-ai-creator/` in the current project, then
`~/.claude/skills/limesurvey-ai-creator/`. Below, `<skill-dir>` means that folder.

## Workflow

### 1. Read the request

Take everything the user gave (prompt, pasted questions, uploaded document text). Fill gaps from this table. Do not
interview the user; ask one short question only if the topic or purpose is truly missing.

| Detail | If not given |
| --- | --- |
| Topic, audience, purpose | required |
| Number of questions | what the purpose needs (quick pulse 5-8, standard 10-20); never pad |
| Question types | choose per question (step 2) |
| Groups | one question per group (house rule 1) |
| Language | the language of the request; set `language` to its code (`en`, `hi`, `es`, `fr`, `ar`...) and write every string in it |
| Mandatory | only questions the analysis depends on |
| Skip logic | only where a follow-up makes sense for some answers only (step 4) |

When the user supplies their own questions, keep their wording and order, do not drop or merge any, and only
add what is missing (answer options, type, codes). If their questionnaire has sections, put the section name in
the group `name`; the builder keeps it as a heading in the `.docx` and in each group name.

Honour explicit instructions exactly: a stated number of questions, named types, topics that must be covered.

### 2. Choose a type for every question

Decide from what the respondent must do. Use the range of types the user asked for; do not default everything to
single choice or text. Aliases are accepted in `"type"`.

| Respondent must... | Type (alias) |
| --- | --- |
| pick one from a short list | `L` (single_choice) |
| pick one from a long list (8+) | `!` (dropdown) |
| pick one and add a comment | `O` (list_comment) |
| pick several | `M` (multiple_choice); None (99) is added and made exclusive automatically |
| rate several statements on one scale (Likert) | `F` (array) |
| rate rows on 1-5 or 1-10 | `A` / `B` |
| answer yes/no | `Y` (yes_no) |
| give one 1-5 rating | `5` |
| rank items | `R` (ranking) |
| enter a number / use a slider | `N` (slider via attributes) |
| short answer / paragraph / long essay | `S` / `T` / `U` (short_text, long_text) |
| fill several short fields | `Q` (multi_short_text) |
| give a date | `D` |
| read instructions | `X` (text_display) |

Full list, required fields and attributes: `<skill-dir>/references/question-types.md`.

Design rules: one idea per question, neutral and non-leading wording, consistent scale direction, an "Other",
"Not applicable" or "Prefer not to say" option where the list cannot be complete, no placeholder labels such as
"Option 1", sensitive questions optional and late. Add a None option (`"none_option": true`) on single-choice questions
where "none of these" is a real answer. Do not invent statistics or claims inside questions.

### 3. Sections and pages

With house rule 1, each question is one page. Use the group `name` in the spec as the **section heading**
(for example "Demographics", "Experience"); several questions may share one section in the spec and the builder
still gives each question its own LimeSurvey group (named `Section - Q003`) while the `.docx` shows the section once.
Group-level `relevance` is copied to each question's group. Keep `settings.format` = `"G"`.

### 4. Logic (only when needed)

Use `relevance` on a question (or group) with ExpressionScript and an explicit question `code` on the question being
referenced. Examples: `Q001 == "1"`, `Q005.NAOK > 3`, `Q004_2.NAOK == "Y"`. Answer codes are the numbers described above.
Quotas, assessments, participant tokens and email templates are not generated; tell the user to set those inside LimeSurvey.

### 5. Write the spec and build both files

Choose a descriptive name, for example `diwali-feedback-2026`. Write `<name>.spec.json` in the current folder (keep it,
so edits can be rebuilt later), then run:

```bash
python <skill-dir>/scripts/build_all.py <name>.spec.json
```

This writes `<name>.lss` and `<name>.docx` next to the spec, runs the checker with the right flags, and prints
`DONE` with the three paths. It refuses to overwrite existing files: ask the user, then add `--force` (or `--name`).
Fix any `Spec errors` and re-run. Read every `WARNING` and every `NOTE` (a NOTE tells you where a None option was added).

Use `--expect-questions N` when the user stated a count. Use `--outdir <folder>` to put the files elsewhere.

### 6. Verify (required)

`build_all.py` already runs `check_lss.py` with `--expect-questions`, `--one-question-per-group` and `--numeric-codes`.
Do not call the survey ready until it printed `DONE`. To re-check a file by hand:

```bash
python <skill-dir>/scripts/check_lss.py <name>.lss --expect-questions N --one-question-per-group --numeric-codes
```

The checker confirms: well-formed XML, question and group counts, every choice/array question has answers and
subquestions, answer codes are 1,2,3... with None = 99 last, checkbox None is exclusive, no empty or placeholder text, no
repeated or near-identical questions, valid logic codes. Then re-read the questions yourself for biased or leading
wording and for overlap between questions, and open the `.docx` text once (or convert it) to confirm it reads correctly.

### 7. Report honestly

Tell the user, briefly:

- the `.lss`, `.docx` and spec paths (the user can download or open both from that folder);
- language, number of questions (= number of groups), the types used, where None (99) was added;
- any assumptions, any warnings you saw and what you did about them;
- import steps: LimeSurvey admin, **Surveys**, **Create a new survey**, **Import**, choose the `.lss`,
  **Import survey**. It arrives inactive: review it, then **Activate**;
- that you could not test the import into their LimeSurvey from here, and that they should read every question before launching.

## If LimeSurvey rejects the file

The default output is the classic layout (DBVersion 356) that LimeSurvey 3.x to 6.x accept. If the import fails,
rebuild the same spec in the LimeSurvey 5/6 layout and check again:

```bash
python <skill-dir>/scripts/build_all.py <name>.spec.json --name <name>-modern --layout modern
```

If it still fails, ask the user for the exact error text and their LimeSurvey version.

## Spec shape

```json
{
  "title": "...", "description": "", "welcome": "<p>...</p>", "end_message": "<p>...</p>",
  "language": "en",
  "settings": {"format": "G", "show_progress": true},
  "groups": [
    {"name": "Section name", "description": "", "relevance": "",
     "questions": [
       {"type": "single_choice", "code": "Q001", "text": "...", "mandatory": true,
        "options": ["First option", "Second option"], "none_option": false,
        "relevance": "", "help": "", "attributes": {}}
     ]}
  ]
}
```

Field rules: `options` = answer choices (types `L ! O F H R 1`); `subquestions` = checkbox items or matrix rows (types
`M P K Q A B C E F H ; : 1`); `columns` = column labels (types `;` `:`). Items are plain strings (recommended; they get
codes 1, 2, 3 ...). Explicit `{"code": "...", "text": "..."}` codes on options and checkbox items are **replaced** by
1, 2, 3 ... (None = 99) while `numeric_codes` is on; the builder prints a NOTE when it does that, so fix any `relevance`
that used the old codes. Set `"numeric_codes": false` only if the user insists on their own codes. Answer codes: at most 5 letters or digits. Question codes start with a letter, at most 20 characters.
Use plain text in questions; `welcome` and `end_message` may use simple HTML such as `<p>`.
A complete example is in `<skill-dir>/assets/example_grouped_spec.json` (format only: never copy its topics).

Optional `settings` added for the house rules: `group_per_question` (default true), `numeric_codes` (default true; also forces
None = 99 and fixes a stale exclusive-option code),
`auto_none` (default true: None added to checkbox questions), `none_label` (override the None text).
With all three switched off the output is identical to the original generator.

## Not supported

Quotas, assessments, participant tokens, email templates, plugin-only question types. Say so instead of promising them.

## Safety

- Never request, print or store API keys or passwords.
- For health, finance, children or other sensitive personal data: make questions optional, add "Prefer not to say", and
  remind the user about consent and privacy law.
- Never overwrite a file the user supplied (build_all.py refuses to overwrite without `--force`).
