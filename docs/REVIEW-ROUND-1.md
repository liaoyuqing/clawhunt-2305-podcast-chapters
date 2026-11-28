"""Ticket 2305 review round 1 - three defects, each fixed with a failing test.

This file is the readable record of what the precheck said and what changed,
kept inside the repository so a reviewer can check the claim against the code
instead of taking the delivery text on trust.

defect 1 (critic:correctness): "relies on a deterministic stub generator
instead of actually using the specified prompt to drive an LLM".
  -> app/generator/http_model.py: one HTTP round trip to an OpenAI-compatible
     chat completions endpoint, endpoint and key injected, no default.
  -> app/generator/prompted.py: PromptedChapterGenerator renders the delivered
     ip.chapters.v{n} system and user messages for the batch and parses the
     reply; the retry appends the previous schema errors as a second turn.
  -> tests/test_prompted.py drives the real prompt through a fake transport
     and asserts the messages that would go over the wire, including the
     repair turn, so "the prompt is used" is an assertion, not a claim.
  The five sample episodes still run on the stub: no model credentials exist
  in this environment, and deterministic output is what makes the Schema,
  coverage and grounding numbers repeatable. Both generators implement the
  same protocol and both go through the same validator.

defect 1b: "the sliding window implementation risks missing segments or
creating non-contiguous batches".
  -> plan_windows() already asserts that every segment lands in at least one
     batch before it returns; it now also asserts each batch is a contiguous
     run of seq numbers, that batches are strictly ordered, and that the
     overlap only ever repeats segments (never skips one).
  -> tests/test_windows.py covers the 40-minute, 55-minute and single-batch
     cases plus the contiguity assertion.

defect 2 (critic:safety): "the grounding check uses substring matching for
numbers and entities (e.g. 1 matches 10, 10 matches 100)".
  -> app/grounding.py compares whole numeric tokens, digits and unit together
     ("3800万" is not "3800" and not "4700"), so neither a prefix nor an
     extension of a real number can pass.
  -> a whitelist cannot catch a company nobody listed, so the checker also
     requires every run of four or more Chinese characters in the title and
     summary to occur verbatim in the chapter text.
  -> tests/test_grounding.py plants 470 next to a real 4700, 47000 next to a
     real 4700, and an invented company absent from the whitelist; each must
     be reported.

defect 3 (critic:safety): "the AST-based check for the L1 draft queue lacks a
strict whitelist, permitting any non-blacklisted networking call".
  -> tests/test_queue.py now asserts the imported module set is a fixed
     whitelist rather than the absence of a blacklist, and asserts that no
     name in the module (import, call or attribute) contains any of a list of
     outbound verbs. A new import fails the test until it is reviewed.

What the review did not accept: the pipeline is still not exercised against a
live model, because no key or endpoint is available to this delivery and
inventing one would have produced a number nobody could reproduce. That limit
is stated in the delivery text under "not covered" rather than papered over.
