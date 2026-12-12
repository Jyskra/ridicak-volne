import { explanationEvidence } from "./model.mjs";

// A reviewer can approve one reusable rule and bind it to a finite list
// of checked distractors. Never infer membership from a word or a topic.
export function compileRules(rules, questions) {
  const approvals = Object.create(null);
  for (const rule of rules) {
    if (
      !rule.verified ||
      !rule.id ||
      !rule.why?.trim() ||
      !rule.tip?.trim() ||
      !rule.sourceUrl ||
      !rule.reviewedBy ||
      !rule.reviewedOn ||
      !Array.isArray(rule.bindings)
    )
      continue;
    for (const binding of rule.bindings) {
      const q = questions.get(binding.id);
      if (
        !q ||
        binding.evidence !== explanationEvidence(q) ||
        binding.choice === q.correctId ||
        !q.choices.some((item) => item.id === binding.choice)
      )
        continue;
      if ((q.image || q.media?.length || q.choices.some((item) => item.image)) && !binding.visualEvidence?.trim())
        continue;
      const item = (approvals[q.id] ??= {
        verified: true,
        evidence: binding.evidence,
        reviewedBy: rule.reviewedBy,
        reviewedOn: rule.reviewedOn,
        byChoice: Object.create(null),
      });
      if (item.byChoice[binding.choice] || item.reviewedBy !== rule.reviewedBy || item.reviewedOn !== rule.reviewedOn)
        throw new Error("Conflicting explanation approvals for " + q.id);
      item.byChoice[binding.choice] = { why: rule.why, tip: rule.tip, sourceUrl: rule.sourceUrl, ruleId: rule.id };
    }
  }
  return approvals;
}

export const approvedRules = [];
export const approvedExplanations = {};
