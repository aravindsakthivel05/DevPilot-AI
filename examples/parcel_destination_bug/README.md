# Parcel destination fixture

`shipping_quote` supports `domestic` and `international`. A different destination with a valid weight should raise `ValueError("Unsupported destination")`. The USD quote format, rates, minimum price, and weight validation are part of the existing contract.

Index this folder in DevPilot and ask: “Why does `shipping_quote(2, 'offshore')` return a quote? Draft the smallest fix and a regression test.” The reference patch and test live outside this folder so they are unavailable to retrieval when this fixture is indexed by itself.

From the DevPilot root, run `python -m scripts.check_parcel_destination_fixture` to verify the reference in a temporary copy. The three existing tests should pass. The added test should fail on the broken code, then all four should pass with the reference patch applied.
