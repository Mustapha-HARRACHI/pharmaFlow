from pydantic import BaseModel


class DataAvailabilityResponse(BaseModel):
    articles_count: int
    consommations_count: int
    has_articles: bool
    has_consommations: bool
