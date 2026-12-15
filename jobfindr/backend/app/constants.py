APPLICATION_STATUSES = ["interested", "preparing", "awaiting_approval", "ready_to_submit", "submitted",
                        "assessment", "interview", "offer", "rejected", "withdrawn", "archived"]
SUBMITTED_OR_LATER = {"submitted", "assessment", "interview", "offer", "rejected"}
RESPONDED = {"assessment", "interview", "offer", "rejected"}
SOURCE_KINDS = ["rss", "website", "ats", "telegram", "url"]
CATEGORIES = ["software_development", "customer_support", "virtual_assistant", "content_writing",
              "social_media", "digital_marketing", "executive_assistant", "design", "data", "sales", "other"]
CATEGORY_KEYWORDS = {
    "software_development": ["developer", "engineer", "programmer", "devops", "frontend", "backend", "full stack", "fullstack", "software"],
    "customer_support": ["customer support", "customer success", "customer service", "support agent", "support specialist", "helpdesk", "support team"],
    "virtual_assistant": ["virtual assistant", "administrative assistant", "admin assistant", "office assistant"],
    "content_writing": ["writer", "copywriter", "content", "editor", "technical writer"],
    "social_media": ["social media", "community manager"],
    "digital_marketing": ["marketing", "seo", "growth", "ppc", "email marketing"],
    "executive_assistant": ["executive assistant", "personal assistant", "chief of staff"],
    "design": ["designer", "ux", "ui design", "graphic"],
    "data": ["data analyst", "data scientist", "analytics", "data engineer", "bi analyst"],
    "sales": ["sales", "account executive", "business development", "sdr", "bdr"],
}
WORK_MODES = ["remote", "hybrid", "onsite"]
EMPLOYMENT_TYPES = ["full_time", "part_time", "contract", "internship", "temporary", "freelance"]
def match_category(score: int) -> str:
    return "excellent" if score >= 85 else "strong" if score >= 70 else "moderate" if score >= 50 else "low"
