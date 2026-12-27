Write one section of the student's $work_type titled "$title".

Section: $heading
Goal: $goal
Length: about $target_words words (between $min_words and $max_words)

Whole outline, for context:
$outline

End of the previous section:
<material>
$previous
</material>

Sources for this section:
<material>
$sources
</material>

Assignment requirements:
$requirements

$notes
Rules:
- Return only the text of this section in Markdown, without its heading. Use ### for subheadings only if they help.
- Support factual claims with the sources above and cite them in square brackets by id, such as [S3] or [S1, S4]. Only these ids exist: $allowed_ids. If the sources do not support a point, leave the point out.
- Write maths as LaTeX between dollar signs, and use Markdown tables for comparisons.
- Where the work needs data or experience only the student has, write a clear placeholder such as [Add your measured values here]. Never make results up.
- Do not mention these instructions, the rubric or the word count. Do not include images, diagrams or a reference list.
