import re
from app.core.config import settings
from app.humanizer.locker import TokenLocker
from app.humanizer.metrics import analyze_paragraph, analyze_text
from app.humanizer.rewriter import rewriter
from app.humanizer.schemas import HumanizeMetrics, HumanizeResponse, ParagraphDiagnostic, Tone

class HumanizerPipeline:
    def __init__(self):
        self.locker = TokenLocker()

    async def _paragraphs(self, text: str, tone: Tone, style_sample: str | None, personal_notes: str | None):
        fragments = re.split(r"(\n\s*\n)", text)
        diagnostics: list[ParagraphDiagnostic] = []
        rewritten_count = skipped_count = citation_count = protected_count = 0
        for index in range(0, len(fragments), 2):
            paragraph = fragments[index]
            if not paragraph.strip(): continue
            before = analyze_paragraph(paragraph)
            locker = self.locker.lock(paragraph)
            citation_count += locker.citations
            protected_count += len(locker.tokens)
            if not before["needs_polish"]:
                skipped_count += 1
                diagnostics.append(ParagraphDiagnostic(index=index//2, before_burstiness=before["burstiness_score"], after_burstiness=before["burstiness_score"], opener_diversity_score=before["opener_diversity_score"], after_opener_diversity_score=before["opener_diversity_score"], filler_phrases_found=before["filler_phrases_found"], rewritten=False, skipped_reason="No polish signal"))
                continue
            if not rewriter.configured:
                skipped_count += 1
                diagnostics.append(ParagraphDiagnostic(index=index//2, before_burstiness=before["burstiness_score"], after_burstiness=before["burstiness_score"], opener_diversity_score=before["opener_diversity_score"], after_opener_diversity_score=before["opener_diversity_score"], filler_phrases_found=before["filler_phrases_found"], rewritten=False, skipped_reason="Humanizer key is not configured"))
                continue
            try:
                generated = await rewriter.rewrite(locker.text, tone, style_sample, personal_notes)
                unlocked, intact = locker.unlock(generated)
                after = analyze_paragraph(unlocked)
                if not intact:
                    reason = "Protected tokens changed; kept original paragraph"
                elif after["burstiness_score"] < before["burstiness_score"]:
                    reason = "Rhythm score decreased; kept original paragraph"
                elif not unlocked.strip():
                    reason = "Empty rewrite; kept original paragraph"
                else:
                    fragments[index] = unlocked
                    rewritten_count += 1
                    diagnostics.append(ParagraphDiagnostic(index=index//2, before_burstiness=before["burstiness_score"], after_burstiness=after["burstiness_score"], opener_diversity_score=before["opener_diversity_score"], after_opener_diversity_score=after["opener_diversity_score"], filler_phrases_found=before["filler_phrases_found"], rewritten=True, preserved_tokens=len(locker.tokens)))
                    continue
                skipped_count += 1
                diagnostics.append(ParagraphDiagnostic(index=index//2, before_burstiness=before["burstiness_score"], after_burstiness=before["burstiness_score"], opener_diversity_score=before["opener_diversity_score"], after_opener_diversity_score=before["opener_diversity_score"], filler_phrases_found=before["filler_phrases_found"], rewritten=False, skipped_reason=reason, preserved_tokens=len(locker.tokens)))
            except Exception:
                skipped_count += 1
                diagnostics.append(ParagraphDiagnostic(index=index//2, before_burstiness=before["burstiness_score"], after_burstiness=before["burstiness_score"], opener_diversity_score=before["opener_diversity_score"], after_opener_diversity_score=before["opener_diversity_score"], filler_phrases_found=before["filler_phrases_found"], rewritten=False, skipped_reason="Rewrite failed; kept original paragraph", preserved_tokens=len(locker.tokens)))
        return "".join(fragments), diagnostics, rewritten_count, skipped_count, citation_count, protected_count

    async def humanize_text(self, text: str, tone: Tone = "natural_student", style_sample: str | None = None, personal_notes: str | None = None) -> HumanizeResponse:
        before_data = analyze_text(text)
        if not settings.humanizer_enabled:
            return HumanizeResponse(configured=False, refined_text=text, before_metrics=HumanizeMetrics(**{k:v for k,v in before_data.items() if k != "paragraphs"}), after_metrics=HumanizeMetrics(**{k:v for k,v in before_data.items() if k != "paragraphs"}), message="Humanizer is disabled by HUMANIZER_ENABLED.")
        refined, diagnostics, rewritten, skipped, citations, protected = await self._paragraphs(text, tone, style_sample, personal_notes)
        after_data = analyze_text(refined)
        before = HumanizeMetrics(**{k:v for k,v in before_data.items() if k != "paragraphs"}, paragraphs_rewritten=rewritten, paragraphs_skipped=skipped, citations_preserved=citations, protected_tokens_preserved=protected)
        after = HumanizeMetrics(**{k:v for k,v in after_data.items() if k != "paragraphs"}, paragraphs_rewritten=rewritten, paragraphs_skipped=skipped, citations_preserved=citations, protected_tokens_preserved=protected)
        configured = rewriter.configured
        message = "" if configured else "Local diagnostics completed; configure HUMANIZER_GROQ_API_KEY to rewrite flagged paragraphs."
        return HumanizeResponse(configured=configured, refined_text=refined, before_metrics=before, after_metrics=after, paragraph_diagnostics=diagnostics, message=message)

    async def humanize_draft(self, draft: dict, tone: Tone = "natural_student", style_sample: str | None = None, personal_notes: str | None = None) -> HumanizeResponse:
        refined = {**draft, "sections":[dict(section) for section in draft.get("sections", [])]}
        sections = [section for section in refined["sections"] if section.get("body", "").strip()]
        before_text = "\n\n".join(section["body"] for section in sections)
        results = []
        for section in sections:
            result = await self.humanize_text(section["body"], tone, style_sample, personal_notes)
            section["body"] = result.refined_text
            results.append(result)
        after_text = "\n\n".join(section["body"] for section in sections)
        before_data, after_data = analyze_text(before_text), analyze_text(after_text)
        rewritten = sum(result.before_metrics.paragraphs_rewritten for result in results)
        skipped = sum(result.before_metrics.paragraphs_skipped for result in results)
        citations = sum(result.before_metrics.citations_preserved for result in results)
        protected = sum(result.before_metrics.protected_tokens_preserved for result in results)
        before = HumanizeMetrics(**{k:v for k,v in before_data.items() if k != "paragraphs"}, paragraphs_rewritten=rewritten, paragraphs_skipped=skipped, citations_preserved=citations, protected_tokens_preserved=protected)
        after = HumanizeMetrics(**{k:v for k,v in after_data.items() if k != "paragraphs"}, paragraphs_rewritten=rewritten, paragraphs_skipped=skipped, citations_preserved=citations, protected_tokens_preserved=protected)
        return HumanizeResponse(configured=rewriter.configured and settings.humanizer_enabled, refined_text=after_text, refined_draft=refined, before_metrics=before, after_metrics=after, paragraph_diagnostics=[d for result in results for d in result.paragraph_diagnostics], message=next((r.message for r in results if r.message), ""))
