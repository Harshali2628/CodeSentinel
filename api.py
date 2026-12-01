from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from utils.ai_reviewer import review_code
from utils.rules import RULES, run_custom_rules, summarize

app = FastAPI(
    title="AI Code Review API",
    version="1.1.0"
)


class CodeRequest(BaseModel):
    code: str


@app.get("/")
def home():
    return {"message": "AI Code Review API Running"}


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.post("/review")
def review(request: CodeRequest):
    """AI code review powered by Gemini."""
    try:
        result = review_code(request.code)
    except Exception as exc:  # network, quota or API-key problems
        raise HTTPException(status_code=502, detail=f"AI review failed: {exc}")
    return {"review": result}


@app.post("/rules")
def rules(request: CodeRequest):
    """Run the custom AST rules. No LLM and no API key needed."""
    findings = run_custom_rules(request.code)
    return {
        "rules_checked": len(RULES),
        "total_findings": len(findings),
        "by_severity": summarize(findings),
        "findings": [f.as_dict() for f in findings],
    }
