Review sections of a student's $work_type titled "$title". Be strict about evidence and fair about style.

Requirements and rubric:
<material>
$requirements
</material>

Outline:
$outline

Sources available:
<material>
$sources
</material>

Sections to review:
<material>
$sections
</material>

For every section listed above return its `section_id` and:
- `rubric_score`: how well it meets its goal and the requirements, 1 to 5.
- `evidence_score`: whether factual claims are cited and match the source text, 1 to 5. A section without factual claims scores 5.
- `consistency_score`: whether it agrees with the other sections and avoids repetition, 1 to 5.
- `verdict`: "accept"; "rewrite" when the text must change but the sources are enough; "research" when important claims need better sources.
- `issues`: at most 3, each one specific sentence a student can act on. Use "must_fix" for unsupported claims, contradictions or a missed requirement, and "note" for everything else. Placeholders asking the student for their own data are correct; mention them as a note.
