"""Mock local document corpus -- what search_documents() searches over.
Deliberately includes two documents that CONTRADICT each other (doc3 vs
doc4) so self-check's contradiction detection has something real to find."""

MOCK_DOCUMENTS = [
    {"id": "doc1", "title": "Q3 Revenue Report", "content":
     "Q3 revenue reached 4.2 million dollars, up 12 percent from Q2. "
     "The growth was driven primarily by the enterprise segment."},
    {"id": "doc2", "title": "Customer Retention Analysis", "content":
     "Customer retention improved to 91 percent in Q3, compared to 87 "
     "percent in Q2. Churn was concentrated in the small-business tier."},
    {"id": "doc3", "title": "Engineering Headcount Plan", "content":
     "The engineering team plans to grow headcount by 15 people in Q4, "
     "focused on the platform and infrastructure teams."},
    {"id": "doc4", "title": "Budget Freeze Memo", "content":
     "Due to Q4 budget constraints, all hiring is frozen until further "
     "notice, including engineering roles."},
    {"id": "doc5", "title": "Product Roadmap Summary", "content":
     "The product roadmap for next year includes a mobile app launch "
     "in Q1 and an API v2 release in Q2."},
]
