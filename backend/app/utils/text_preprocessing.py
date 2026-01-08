import re
from typing import Optional


def clean_text(text: str) -> str:
    """
    Clean and normalize text for sentiment analysis.

    Steps:
    1. Remove URLs
    2. Remove Reddit-specific formatting
    3. Remove excessive whitespace
    4. Handle common financial abbreviations
    5. Remove special characters (but keep sentence structure)

    Args:
        text: Raw text from Reddit post

    Returns:
        Cleaned text ready for sentiment analysis
    """
    if not text:
        return ""

    # Convert to lowercase for consistency
    text = text.lower()

    # Remove URLs (http, https, www)
    text = re.sub(r'http\S+|www\.\S+', '', text)

    # Remove Reddit-specific formatting
    text = re.sub(r'/r/\w+', '', text)  # Remove subreddit mentions
    text = re.sub(r'/u/\w+', '', text)  # Remove user mentions
    text = re.sub(r'u/\w+', '', text)   # Remove user mentions (without leading /)

    # Remove markdown formatting
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)  # Bold
    text = re.sub(r'\*(.+?)\*', r'\1', text)      # Italic
    text = re.sub(r'~~(.+?)~~', r'\1', text)      # Strikethrough
    text = re.sub(r'\[(.+?)\]\(.+?\)', r'\1', text)  # Links [text](url)

    # Remove emojis and special unicode characters
    text = re.sub(r'[^\x00-\x7F]+', ' ', text)

    # Expand common financial/Reddit abbreviations
    text = expand_abbreviations(text)

    # Remove ticker symbols format but keep the text (e.g., $AAPL -> AAPL)
    text = re.sub(r'\$([A-Za-z]+)', r'\1', text)

    # Remove special characters but keep basic punctuation
    text = re.sub(r'[^a-zA-Z0-9\s.,!?\'"-]', ' ', text)

    # Remove excessive whitespace
    text = re.sub(r'\s+', ' ', text)

    # Remove leading/trailing whitespace
    text = text.strip()

    return text


def expand_abbreviations(text: str) -> str:
    """
    Expand common financial and Reddit abbreviations.

    This helps the sentiment model understand slang terms.
    """
    abbreviations = {
        # Bullish terms
        r'\bbull\b': 'bullish',
        r'\bbulls\b': 'bullish investors',
        r'\bmoon\b': 'price increase significantly',
        r'\bmooning\b': 'increasing significantly',
        r'\bto the moon\b': 'will increase significantly',
        r'\brocket\b': 'rapid increase',
        r'\bhodl\b': 'hold long term',
        r'\bdiamond hands\b': 'holding despite volatility',
        r'\bbuy the dip\b': 'buy when price drops',
        r'\btendies\b': 'profits',
        r'\bgains\b': 'profits',
        r'\bape\b': 'retail investor',
        r'\bapes\b': 'retail investors',

        # Bearish terms
        r'\bbear\b': 'bearish',
        r'\bbears\b': 'bearish investors',
        r'\bpaper hands\b': 'selling due to fear',
        r'\bbagholding\b': 'holding losing position',
        r'\bbagholder\b': 'investor with losing position',
        r'\bred\b': 'negative price movement',
        r'\bcrash\b': 'significant price drop',
        r'\bdump\b': 'rapid sell off',
        r'\bdumping\b': 'selling rapidly',
        r'\bshort\b': 'betting on price decrease',
        r'\bshorting\b': 'betting against',

        # Neutral/General
        r'\bdd\b': 'due diligence research',
        r'\byolo\b': 'high risk investment',
        r'\bfomo\b': 'fear of missing out',
        r'\bfd\b': 'risky options trade',
        r'\bimho\b': 'in my humble opinion',
        r'\bimo\b': 'in my opinion',
        r'\btldr\b': 'summary',
        r'\bwsb\b': 'wallstreetbets',
    }

    for pattern, replacement in abbreviations.items():
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

    return text


def is_valid_for_analysis(text: str, min_length: int = 10) -> bool:
    """
    Check if text is suitable for sentiment analysis.

    Args:
        text: Cleaned text
        min_length: Minimum character length

    Returns:
        True if text should be analyzed
    """
    if not text:
        return False

    # Too short
    if len(text) < min_length:
        return False

    # Just numbers or punctuation
    if not re.search(r'[a-zA-Z]{3,}', text):
        return False

    return True


def truncate_for_model(text: str, max_length: int = 512) -> str:
    """
    Truncate text to fit model's maximum input length.

    FinBERT has a max sequence length of 512 tokens.
    We truncate at word boundaries to avoid cutting mid-word.

    Args:
        text: Input text
        max_length: Maximum character length (approximate)

    Returns:
        Truncated text
    """
    if len(text) <= max_length:
        return text

    # Truncate at word boundary
    truncated = text[:max_length]
    last_space = truncated.rfind(' ')

    if last_space > max_length * 0.8:  # If we can find a reasonable break point
        truncated = truncated[:last_space]

    return truncated + "..."


def preprocess_for_sentiment(text: str) -> Optional[str]:
    """
    Full preprocessing pipeline for sentiment analysis.

    Args:
        text: Raw text from Reddit

    Returns:
        Preprocessed text ready for FinBERT, or None if invalid
    """
    # Clean the text
    cleaned = clean_text(text)

    # Check if valid
    if not is_valid_for_analysis(cleaned):
        return None

    # Truncate for model
    processed = truncate_for_model(cleaned)

    return processed