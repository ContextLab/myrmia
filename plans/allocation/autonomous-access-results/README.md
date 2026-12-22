# Why the first autonomous field-log attempt stopped

**The Direct model repeated its tool manual until the output limit.** On `e387e62` we began the [frozen development check](../autonomous-access.md) with Llama 3.2 3B. The first generation stopped at 512 tokens. No command ran. No answer reached a user. The stop rule prevented the second, Myrmia assignment from starting. This is one failed Direct control, zero paired comparisons and zero paper scores.

> What was the final count in the Bay field log? Cite the date, the original entry and the correction.

[Exact original question, system and user messages, raw assistant text and accounting](observation.json)

The Direct loop appended generic help and the first 593 bytes of the 9,939-byte file to the question. The opening July 1 count of 37 was visible. The July 19 correction to 42 was outside that preview. The assistant wrote 16 occurrences of MYRMIA, including 11 read strings at offset 593 surrounded by explanatory prose. The offset made sense as a next page. The guard rejected the incomplete response before Direct could parse it. We supplied no correction and made no retry.

The template measured 592 input tokens. The service reported 593 input tokens and 512 generated tokens. The one-token difference falls within the allowed margin. The guard reserved 1,233 tokens and rejected the reply before accepting a usage receipt. The server log independently confirms all 1,105 tokens. One launch and release matched the service timings with no context truncation. Dispatch through response took 16.28 seconds. The observer's top-level stop says “Stopped trial”. The private history and recorded Direct result preserve “Incomplete assistant response” and the wire finish reason was `length`.

This failure occurred before evidence retrieval, with ample room for the first input. Copying the examples is consistent with a confusing instruction format or a weak model. A single attempt cannot distinguish them. The [scripted successes](../checked-access-results/README.md) still establish only that the tools and history can work when supplied correct operations. Keep this attempt frozen and QASPER closed. Use a separate development source to compare prompt formats. No change to the model or budget can rescue this observation.
