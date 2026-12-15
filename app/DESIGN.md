# Safe Release: design record

The page follows the owner's design guide: a sticky top bar, then a toolbar card over content cards. One file, `app/static/index.html`, no build step.

## Shell

- Top bar, one row of 40px controls: the title, the view tabs, the source date ("Fictional data to Nov 29, 2026", shown once), the audience control, the theme button, the Reset button and the one primary button, "New week". After the live drop the button reads "Week loaded" and stays disabled.
- The audience control has two options: Clayton (the private view) and Public (the outside view). The brief asks for one of each. The engine and the server still honour all five release labels (leadership, civic_partner, business_partner, donor, public).
- Each view is a toolbar card over one or two content cards, 12px apart, 1240px wide at most, 16px gutters.
- The toolbar card has 8px padding and up to two 40px rows. Row one holds secondary tabs and a filter. Row two holds a one-line description and a counter. A view with no secondary tabs has row two only.
- The view, the audience and the theme are remembered in localStorage. The theme follows the device until the toggle is used.

## Views

| View | Toolbar | Content |
|------|---------|---------|
| Goals | "Worst first." Counter: goals this audience gets. | Table: Goal, Status, Now, Target, Owner. The status rule and period sit in the pill's tooltip. The G07 decision is a second line in its row, for Clayton, only when at risk. |
| Requests | Period and the rate rule. Counter: weeks. | Received, Fulfilled, Rate, then every week, newest first. A week with no requests reads "No requests". |
| How it works | "Every table takes these seven steps before the public sees a number." | One card, seven numbered steps, each with one sentence and one small picture drawn from the live Public view: rows in, the labels, the small group, the subtraction test, the partner groups, the retest, and the draft that a person approves. Last tab, because explanation comes last. |
| Survey | Measures as secondary tabs, a two-option segment filter, the measure's definition. Counter: rows shown of rows total. | The grid (areas as columns, periods as rows), then "Can a hidden group be worked out?" with Before and After. A blocked audience gets one sentence and no grid. |
| Update | What the draft is built from. Counter: Claude or template. | The draft, a "checked" or "failed check" pill, Approve. |
| Sponsor card | The warm-up period and rule. Counter: days. | Three figures, the day rows, one sentence, "Add Dec 9". |
| Check a table | Samples and Paste as secondary tabs. Counter: rows in the table. | Step 1: the proposed mapping as editable controls. Step 2: "Confirm and run", then the rows that were hidden, the proof, and "Download safe CSV". |

## Rules

- Text sizes: 13px (toolbars, tables), 15px body, 20px for figures and the title, and 10.5px mono uppercase for column headers.
- Fonts: Archivo (title, figures), IBM Plex Sans (reading), IBM Plex Mono (counts, column headers, arithmetic).
- Grayscale plus one accent. Selected is inverted. The accent is the keyboard focus ring only.
- All colour goes through CSS variables, with a light and a dark value for each.
- Radii: cards 12px, controls 6px, selected segment 4px, inset boxes 8px, pills 999px. Squircle corners at 1.5 times the radius where the browser supports them.
- Spacing on a 4px scale. Controls in a row are 40px high.
- Every table: separate borders, a header row that sticks under the top bar, numbers right-aligned in tabular figures.
- Secondary context goes in a tooltip, shown on hover and on keyboard focus.
- At 720px and below: the bar wraps, tabs scroll inside the bar, Target and Owner hide, the survey grid turns (areas as rows, counts in tooltips), and the survey toolbar's filter drops to its own 40px row.
- A hidden survey cell is a muted pill reading "hidden": solid outline for a small group, dashed for a protective one. A hidden cell is never 0.

## Exceptions

| Exception | Principle it breaks | Why | Since |
|-----------|---------------------|-----|-------|
| Status pills use a quiet red and amber | Grayscale plus one accent | The colour means something: it marks the goals that need a person. | Dec 14, 2026 |
| Approve is a second filled button, inside Update | One primary action | Approving is that view's only job. | Dec 14, 2026 |
| "Confirm and run" is a filled button, inside Check a table | One primary action | Confirming the mapping is that view's only job. | Dec 14, 2026 |
| The survey counter repeats what the proof card implies | Say each thing once | The counter is the share still shown; the proof card is the count hidden. Both are read at a glance. | Dec 14, 2026 |
| Light theme faint text is ink at 66%, not 58% | Token table | At 58% the faint text measured 4.2 to 4.4 to 1 on the light surfaces, under AA. | Dec 14, 2026 |
| The top bar's date is two short lines at desktop width | One line of quiet text | Six view tabs and the global controls leave no room for it on one line at 1240px. | Dec 14, 2026 |
