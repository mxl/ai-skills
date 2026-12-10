---
name: human-writing
description: Use for any text a person other than the user will read — a message, email, post, document, page or file, including drafts delivered in chat — and for explicit requests to edit, proofread, humanize or review language. Routes Russian to ru-text and humanizer-ru, English to stop-slop, and genre work to cold-email, emails, social, copywriting or copy-editing. Not for ordinary session replies, commentary, internal notes, plans, code, PRs or commits.
---

# Human writing

Sole automatic gateway for language editing. Load it when the audience is someone other than the user; route the actual work to the language and genre skills below.

## 1. Load when the audience is not the user

Load for text another person will read: a message or email to a colleague, client or group; a post or public reply; a document, file, page or report; and any draft produced for delivery, including one shown in chat.

Do not load for ordinary session replies, surrounding commentary, internal notes and plans, code, pull requests or commits.

Subagents follow the same rule. Whoever drafts the artifact runs the pass; the primary agent checks before delivery only when needed and does not repeat a pass on unchanged text.

If the intended audience is genuinely unclear and the answer changes the routing, ask once. When the audience is clear, do not ask.

The user may ask for language edits directly, or invoke a language skill by exact `$` id. Then work only on the artifact named, never on the surrounding chat.

Do not announce that this skill is in use.

## 2. Keep the work to writing

This skill changes language only. Existing authorization, permissions and mandatory tool confirmations still apply to the artifact and to whatever sends it. Show a pre-send preview only when the user asks for one, unless a higher tool rule requires it; a genre skill's recommendation to preview does not add an authorization step.

Keep quoted material, source text, identifiers, code, URLs and names as they are. Report a problem in quoted text if it matters; never rewrite it.

Never apply Russian and English rules to the same passage.

## 3. Choose the language pass

Russian text: load `ru-text` for typography and general quality, and `humanizer-ru` when the text is your own draft or the user asks to remove an AI manner. On your own draft, `humanizer-ru` preserves facts and voice; for requested editing, use the mode that matches the request.

English text: load `stop-slop` only for English.

Call the exact skill id even when it is hidden from automatic discovery.

## 4. Choose the genre pass

When the artifact is one of these, load the matching skill and follow it for content:

- cold outreach, first-touch or follow-up sales email → `cold-email`
- lifecycle, drip, onboarding or win-back automated sequence → `emails`
- social post, thread, carousel or short-form caption → `social`
- new marketing copy for a page, ad, landing or product → `copywriting`
- revision of existing marketing copy or content → `copy-editing`

Skip genre routing when no genre matches; the language pass still applies.

## 5. Ask when a selected skill is unavailable

Before editing, try to load all selected language and genre skills. If any are unavailable, name them and ask the user to choose: install the missing skills or continue without them. Wait for the user's choice. If they choose installation, resume only when the missing skills can be loaded; if they choose to continue without them, use the skills that loaded and edit without the missing ones.

## 6. Run one pass, scaled to the artifact

Short message to another person (about 1–3 lines): fix typography and obvious awkward or AI-sounding phrasing in one final pass.

Substantial or high-stakes document (proposal, report, client email, published page): first settle what has to be right — structure, claims and evidence, any required call to action — then run one stylistic pass. Do not loop passes or repeat a quality check that already ran.
