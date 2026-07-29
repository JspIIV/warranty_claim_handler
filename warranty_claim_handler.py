# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *
import json


def _addr_key(address) -> str:
    return str(address).strip().lower()


class WarrantyClaimHandler(gl.Contract):
    warranties: TreeMap[str, str]
    warranty_count: bigint
    claims: TreeMap[str, str]
    claim_count: bigint

    def __init__(self) -> None:
        self.warranty_count = bigint(0)
        self.claim_count = bigint(0)

    @gl.public.write
    def register_warranty(
        self,
        product_name: str,
        purchase_date: str,
        warranty_period_months: str,
        coverage_terms: str,
    ) -> None:
        # The owner is whoever registers the warranty, not a name they typed, so
        # nobody can register a warranty in another party's name or file against it.
        owner = _addr_key(gl.message.sender_address.as_hex)
        warranty_id = str(int(self.warranty_count))
        self.warranties[warranty_id] = json.dumps({
            "id": warranty_id,
            "owner": owner,
            "product_name": product_name,
            "purchase_date": purchase_date,
            "warranty_period_months": warranty_period_months,
            "coverage_terms": coverage_terms,
            "status": "ACTIVE",
        })
        self.warranty_count = bigint(int(self.warranty_count) + 1)

    @gl.public.write
    def file_claim(
        self,
        warranty_id: str,
        claim_date: str,
        issue_description: str,
    ) -> None:
        warranty_id = str(warranty_id)
        warranty_raw = self.warranties.get(warranty_id, None)
        if warranty_raw is None:
            raise gl.vm.UserError("[EXPECTED] Warranty not found")
        warranty = json.loads(warranty_raw)
        if warranty["status"] != "ACTIVE":
            raise gl.vm.UserError("[EXPECTED] Warranty is not active")
        if _addr_key(gl.message.sender_address.as_hex) != warranty["owner"]:
            raise gl.vm.UserError("[EXPECTED] Only the warranty owner may file a claim")

        # Storage returns whatever shape the caller sent (the CLI turns a bare
        # number into an int), so coerce before building the prompt.
        product_name = str(warranty["product_name"])
        purchase_date = str(warranty["purchase_date"])
        warranty_period_months = str(warranty["warranty_period_months"])
        coverage_terms = str(warranty["coverage_terms"])
        claim_date = str(claim_date)
        issue_description = str(issue_description)

        def evaluate() -> str:
            task = (
                "You are an impartial warranty claims adjuster.\n\n"
                "PRODUCT: " + product_name + "\n"
                "PURCHASE DATE: " + purchase_date + "\n"
                "WARRANTY PERIOD: " + warranty_period_months + " months\n"
                "COVERAGE TERMS: " + coverage_terms + "\n\n"
                "CLAIM DATE: " + claim_date + "\n"
                "REPORTED ISSUE: " + issue_description + "\n\n"
                "Decide whether this claim is covered by the warranty. Consider whether the claim\n"
                "date falls within the warranty period from the purchase date, whether the issue\n"
                "matches the coverage terms, and whether the described issue looks like a\n"
                "manufacturing defect versus user-caused damage or normal wear and tear.\n"
                "Return ONLY a JSON object:\n"
                "{\"decision\": \"APPROVED\", \"remedy\": \"REPAIR\", \"reasoning\": \"one sentence\"}\n\n"
                "Rules:\n"
                "- decision must be exactly APPROVED, DENIED, or NEEDS_INSPECTION\n"
                "- APPROVED: claim is within warranty period and covered by terms, likely a manufacturing defect\n"
                "- DENIED: claim is out of warranty period, excluded by terms, or clearly user-caused damage\n"
                "- NEEDS_INSPECTION: cannot be determined from the description alone, requires physical inspection\n"
                "- remedy must be exactly REPAIR, REPLACEMENT, REFUND, or NONE\n"
                "- remedy must be NONE if decision is DENIED\n"
                "- reasoning: one sentence explaining the decision\n"
                "Return ONLY the JSON, no other text."
            )
            raw = gl.nondet.exec_prompt(task)
            raw = raw.strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            raw = raw.strip()
            start = raw.find("{")
            end = raw.rfind("}") + 1
            if start >= 0 and end > start:
                raw = raw[start:end]
            parsed = json.loads(raw)
            decision = parsed.get("decision", "NEEDS_INSPECTION")
            if decision not in ("APPROVED", "DENIED", "NEEDS_INSPECTION"):
                decision = "NEEDS_INSPECTION"
            remedy = parsed.get("remedy", "NONE")
            if remedy not in ("REPAIR", "REPLACEMENT", "REFUND", "NONE"):
                remedy = "NONE"
            if decision == "DENIED":
                remedy = "NONE"
            return json.dumps({
                "decision": decision,
                "remedy": remedy,
                "reasoning": str(parsed.get("reasoning", "")),
            })

        result_str = gl.eq_principle.prompt_comparative(
            evaluate,
            principle=(
                "The decision and remedy fields must BOTH match exactly between validators. "
                "Both drive state: REPLACEMENT and REFUND close the warranty while REPAIR "
                "leaves it active, so validators that agreed on the decision but differed on "
                "the remedy would disagree about whether the warranty still exists. Only the "
                "wording of reasoning may differ."
            ),
        )
        result = json.loads(result_str)

        claim_id = str(int(self.claim_count))
        self.claims[claim_id] = json.dumps({
            "id": claim_id,
            "warranty_id": warranty_id,
            "claim_date": claim_date,
            "issue_description": issue_description,
            "result": result,
        })
        self.claim_count = bigint(int(self.claim_count) + 1)

        if result["decision"] == "APPROVED" and result["remedy"] == "REPLACEMENT":
            warranty["status"] = "CLOSED_REPLACED"
            self.warranties[warranty_id] = json.dumps(warranty)
        elif result["decision"] == "APPROVED" and result["remedy"] == "REFUND":
            warranty["status"] = "CLOSED_REFUNDED"
            self.warranties[warranty_id] = json.dumps(warranty)

    @gl.public.view
    def get_claim_result(self, claim_id: str) -> str:
        """Composition surface: only the fields validators had to agree on.

        decision and remedy are bound together in the equivalence rule because
        both drive state, so another contract can act on either one safely.
        """
        data = self.claims.get(str(claim_id), None)
        if data is None:
            return json.dumps({"error": "Claim not found"})
        result = json.loads(data)["result"]
        return json.dumps({
            "decision": result["decision"],
            "remedy": result["remedy"],
        })

    @gl.public.view
    def get_warranty(self, warranty_id: str) -> str:
        data = self.warranties.get(str(warranty_id), None)
        if data is None:
            return json.dumps({"error": "Warranty not found"})
        return data

    @gl.public.view
    def get_all_warranties(self) -> str:
        all_warranties = {}
        for i in range(int(self.warranty_count)):
            wid = str(i)
            all_warranties[wid] = json.loads(self.warranties.get(wid, "{}"))
        return json.dumps(all_warranties)

    @gl.public.view
    def get_claim(self, claim_id: str) -> str:
        data = self.claims.get(str(claim_id), None)
        if data is None:
            return json.dumps({"error": "Claim not found"})
        return data

    @gl.public.view
    def get_all_claims(self) -> str:
        all_claims = {}
        for i in range(int(self.claim_count)):
            cid = str(i)
            all_claims[cid] = json.loads(self.claims.get(cid, "{}"))
        return json.dumps(all_claims)

    @gl.public.view
    def get_total_warranty_count(self) -> bigint:
        return self.warranty_count

    @gl.public.view
    def get_total_claim_count(self) -> bigint:
        return self.claim_count
