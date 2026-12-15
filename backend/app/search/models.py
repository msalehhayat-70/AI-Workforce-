from dataclasses import dataclass


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    content: str  # search provider ka nikala hua page text/snippet (hum khud kisi URL par request nahi bhejte)
