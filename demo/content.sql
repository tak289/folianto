-- The part of the demo's database that comes with it: the files on its made-up server, with
-- their text. Filled by build_index.py, read by frontend/src/demo/.
CREATE TABLE files (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL UNIQUE,      -- absolute, e.g. /srv/documents/history/gettysburg.pdf
    size INTEGER NOT NULL,
    modified TEXT NOT NULL,
    status TEXT NOT NULL,           -- indexed or failed
    error TEXT,
    page_count INTEGER,
    title TEXT NOT NULL,
    metadata_title TEXT,
    author TEXT,
    language TEXT,
    needs_ocr INTEGER NOT NULL DEFAULT 0,
    text_source TEXT NOT NULL DEFAULT 'pdf'
);
CREATE TABLE pages (
    id INTEGER PRIMARY KEY,
    file_id INTEGER NOT NULL REFERENCES files,
    number INTEGER NOT NULL,
    text TEXT NOT NULL
);
CREATE VIRTUAL TABLE pages_fts USING fts5 (
    text, content = 'pages', content_rowid = 'id', tokenize = 'unicode61 remove_diacritics 0'
);
-- Words that share a stem in a language, so that a search finds all forms of a word.
CREATE TABLE word_forms (
    word TEXT NOT NULL,
    language TEXT NOT NULL,
    stem TEXT NOT NULL,
    PRIMARY KEY (word, language)
) WITHOUT ROWID;
CREATE INDEX word_forms_stem ON word_forms (language, stem);
