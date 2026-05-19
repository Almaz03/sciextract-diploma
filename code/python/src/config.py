"""Configuration for the scientific problem extraction pipeline."""

from dataclasses import dataclass, field


@dataclass
class Config:
    # LLM server
    server_url: str = "http://localhost:8080"
    model_name: str = "gemma-3-12b"

    # Generation parameters
    temperature: float = 0.1
    max_tokens: int = 4096
    top_p: float = 0.95

    # Chunking (in approximate tokens; 1 token ≈ 4 chars)
    chunk_size: int = 28000
    chunk_overlap: int = 512

    # Postprocessing
    dedup_threshold: float = 0.85
    embedding_model: str = "all-MiniLM-L6-v2"

    # Verification pass
    use_verification: bool = True

    # Prompt strategy: "focused" (1 main problem), "balanced" (main + sub),  "exhaustive" (all)
    prompt_strategy: str = "focused"

    # If True, send entire document as one chunk (no splitting by sections)
    no_chunking: bool = False

    # Section filtering: send only key sections to LLM
    sections_only: bool = False
    target_sections: list[str] = field(default_factory=lambda: [
        "abstract", "introduction", "conclusion",
    ])

    # Whether the model supports system role in chat (Gemma does not, Qwen/DeepSeek do)
    supports_system_role: bool = False

    # Section priorities (higher = more important)
    section_priorities: dict = field(default_factory=lambda: {
        "abstract": 4,
        "introduction": 3,
        "conclusion": 2,
        "related work": 1,
        "discussion": 1,
    })
