# Question types reference

Use the letter in `"type"` or any alias. Fields in the spec:

- `options` – answer choices (scale 0)
- `options2` – second answer scale (only type `1`)
- `subquestions` – rows / checkbox items (scale 0)
- `columns` – column labels (only types `;` and `:`)

Strings become auto-coded items: **answer options** (types `L ! O R F H 1`) and **checkbox items**
(types `M P`) get codes `1, 2, 3 ...`; matrix rows and text/number rows keep `SQ001, SQ002 ...`.
A "None" item (text such as `None`, `None of the above`, `कोई नहीं`, or `"none_option": true`) is moved to the end
and always gets code `99`. With `numeric_codes` on (default) explicit codes on these items are replaced by 1, 2, 3 ... (None = 99) and a NOTE is
printed; set `numeric_codes: false` to keep your own codes (answer codes: max 5 alphanumeric chars; subquestion codes: alphanumeric).

| Type | Aliases | Needs | Notes |
|------|---------|-------|-------|
| `L` | single_choice, radio, list | options | `other: true` adds "Other"; `none_option: true` adds None (99) |
| `!` | dropdown | options | `other` allowed |
| `O` | list_comment | options | Adds a comment box automatically |
| `M` | multiple_choice, checkbox | subquestions | `other` allowed; None (99) added and made exclusive; attrs `min_answers`, `max_answers` |
| `P` | multiple_choice_comments | subquestions | Each item has a comment box |
| `S` | short_text, text | – | Single line |
| `T` | long_text, paragraph | – | Multi-line |
| `U` | huge_text | – | Very large text box |
| `Y` | yes_no | – | |
| `G` | gender | – | |
| `N` | numeric, number | – | attr `num_value_int_only: 1` for integers |
| `K` | multiple_numeric | subquestions | Several numeric inputs |
| `Q` | multiple_short_text | subquestions | Several text inputs |
| `D` | date | – | Date/time picker |
| `5` | five_point | – | Fixed 1–5 |
| `A` | array_5 | subquestions | Rows rated 1–5 |
| `B` | array_10 | subquestions | Rows rated 1–10 |
| `C` | array_yes_no_uncertain | subquestions | |
| `E` | array_increase_same_decrease | subquestions | |
| `F` | array, likert, matrix | subquestions + options | Rows × custom labels (Likert) |
| `H` | array_by_column | subquestions + options | Labels run down instead of across |
| `;` | array_texts | subquestions + columns | Text inputs in a grid |
| `:` | array_numbers | subquestions + columns | Numeric inputs in a grid |
| `1` | dual_scale | subquestions + options + options2 | Two scales per row; attrs `dualscale_headerA/B` |
| `R` | ranking | options | attr `max_answers` limits ranks |
| `X` | text_display, info | – | Display-only; never mandatory |
| `*` | equation | – | `text` is the expression, e.g. `{Q001_SQ001 + 1}` |
| `\|` | file_upload | – | attrs `max_num_of_files`, `allowed_filetypes`, `max_filesize` |
| `I` | language_switch | – | Only useful for multilingual surveys |

## Common optional question fields

| Field | Meaning |
|-------|---------|
| `code` | Question code (letter first, alphanumeric, ≤20). Auto `Q001…` if omitted |
| `help` | Help text shown under the question |
| `mandatory` | `true`, `false`, or `"soft"` |
| `relevance` | ExpressionScript condition, e.g. `Q001 == "A1"` (show-if logic) |
| `validation_regex` | Regex validation for text/number answers |
| `attributes` | Object of LimeSurvey question attributes (booleans become 1/0) |
| `none_option` | `true` adds a None (99) option to `L ! O M P`; `false` suppresses the automatic one on `M P` |

## Useful attributes

`random_order: 1`, `other_replace_text`, `maximum_chars`, `text_input_width`,
`display_rows`, `numbers_only: 1`, `array_filter` (code of an earlier M/L
question), `answer_width`, `hide_tip: 1`, `page_break: 1`, `min_answers`,
`max_answers`, `em_validation_q` (expression), `em_validation_q_tip`.

## Survey-level `settings`

| Key | Values |
|-----|--------|
| `format` | `G` group by group (default), `S` question by question, `A` all in one |
| `show_progress`, `show_welcome`, `allow_prev`, `allow_save` | true/false |
| `anonymized`, `datestamp`, `ipaddr`, `save_timings` | true/false |
| `template` | theme name, default `vanilla` |
| `date_format` | LimeSurvey date format id (default 1) |

## Choosing between similar types

- Short list, one answer: `L`. Long list (8+): `!`. Add a free comment: `O`.
- Several statements, same scale: one `F` matrix beats many separate questions.
  Use `A`/`B` only when the fixed 1-5 / 1-10 scale is what you want.
- Several numbers: `K`. Numbers across periods or categories: `:`.
- A page of instructions or a section intro: `X` (never mandatory).

## Variants through attributes

Attribute names are passed through unchanged. If LimeSurvey does not honour one, set it
in the question editor.

| Goal | Type + attributes |
| --- | --- |
| Slider | `N` with `slider_layout: 1`, `slider_min`, `slider_max`, `slider_accuracy`, `slider_default` |
| Array as dropdowns | `F` with `use_dropdown: 1` |
| Options in columns | `L` or `M` with `display_columns: 2` |
| Randomised options | `random_order: 1` |
| Exclusive "None of the above" | automatic for `M`/`P` when a None (99) item exists: the builder sets `exclusive_option` = `99` (current LimeSurvey name) and `exclude_all_others` = `99` (legacy name). Several exclusive items: codes separated by `;` |
| Integer-only number | `N` with `num_value_int_only: 1` |
| Limit number of picks | `M` with `min_answers` / `max_answers`; `R` with `max_answers` |
| Show an item only if earlier answer chosen | `array_filter` = earlier question code |
| Custom validation message | `em_validation_q` (expression) + `em_validation_q_tip` |
| New page before question | `page_break: 1` |

## Skip logic examples (`relevance`)

```
Q003 == "A2"                       one answer picked
Q005.NAOK >= 4                     numeric / 5-point answer
Q010_2.NAOK == "Y"                 checkbox item 2 of Q010 is ticked (Q010_99 = the None item)
Q003 == "99"                       the None option of a single-choice question was picked
Q001 == "Y" and Q002 != ""         combined
```
Give referenced questions an explicit `code`; group-level logic uses the group's `relevance` field.
Answer codes are the option numbers: the 2nd option of a single-choice question is `"2"`, None is `"99"`.

## Survey-structure settings added by this skill

| Key | Default | Meaning |
| --- | --- | --- |
| `group_per_question` | `true` | every question becomes its own group (page); the spec's group `name` is kept as a section name |
| `numeric_codes` | `true` | auto answer codes become 1, 2, 3 ... |
| `auto_none` | `true` | checkbox (`M`/`P`) questions get a None (99) option, exclusive |
| `none_label` | by language | text of the added None option (`None`, `कोई नहीं`, `Ninguno`, `Aucun`, `Keine`...) |

With `group_per_question` on, the group-title display is hidden by default (`show_group_info` = `X`), because the group
name is only a technical label; set `show_group_info` to `B`, `N` or `D` to show it.

## Notes from the LimeSurvey manual (what the scripts rely on)

- Question code: unique in the survey, starts with a letter, alphanumeric only. Answer and subquestion codes: alphanumeric,
  unique within the question, answer codes at most 5 characters.
- `mandatory`: `true` (must answer; the "No answer" option is never shown), `"soft"` (warning only) or `false`.
- `array_filter` / `array_filter_exclude` take the code of an earlier checkbox question. The subquestion codes of both
  questions must coincide, otherwise nothing is filtered. Numbered codes make this natural: keep the same item order.
- A row (subquestion) text in an array question written as `Good|Evil` is shown with `Good` on the left and `Evil` on the
  right of the row (semantic differential).
- Ranking with `min_answers` must be non-mandatory, otherwise every item has to be ranked.
- `random_order` is no longer used for ordering answer options from LimeSurvey 5.5.0 (use the answer-order setting in the
  question editor); `keep_codes_order` (LimeSurvey 6.17+) keeps listed codes in place when items are randomised. The builder
  adds `keep_codes_order` = `99` automatically when `random_order` is set on a question that has a None item.
- `hidden: 1` hides a question always (useful for equations); `printable_survey_relevance_help` explains logic on printed forms.
- Always have the user run **Show logic file** in LimeSurvey after import to double-check expressions.

## Languages

Set `language` to one code (`en`, `hi`, `es`, `fr`, `ar`, `ur`, `pt-BR`...) and write all text in
that language.
