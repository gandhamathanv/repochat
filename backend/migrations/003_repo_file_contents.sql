-- Masked full text of every indexed file, so the UI can show a file as a whole
-- (chunks overlap and have gaps, so the file cannot be rebuilt from them).
CREATE TABLE file_contents (
    repo_id     uuid NOT NULL REFERENCES repos(id) ON DELETE CASCADE,
    path        text NOT NULL,
    language    text,
    content     text NOT NULL,
    line_count  integer NOT NULL,
    PRIMARY KEY (repo_id, path)
);
