"""Official, primary data sources. Each returns a list of normalized item dicts.

Item shape (all sources):
    id, source, source_label_en, source_label_es, url, published (ISO date),
    agency_en, agency_es, doc_type_en, doc_type_es, doc_number,
    title_original, lang_original ("en" | "es"),
    title_en, title_es (filled by translation or templates),
    facts (dict of verbatim structured fields), topics (list[str])
"""
