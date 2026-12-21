"""Generate a MySQL 8 DDL reference from the authoritative SQLAlchemy models."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from sqlalchemy.schema import CreateTable, CreateIndex
from sqlalchemy.dialects import mysql
from app.models import db

lines=['-- Sarv System / MySQL 8+ / utf8mb4', '-- Initial schema only; back up before migrations.',
      'SET NAMES utf8mb4;', '']
dialect=mysql.dialect()
for table in db.metadata.sorted_tables:
    table.dialect_options['mysql']['engine']='InnoDB'
    table.dialect_options['mysql']['charset']='utf8mb4'
    table.dialect_options['mysql']['collate']='utf8mb4_unicode_ci'
    lines.append(str(CreateTable(table).compile(dialect=dialect)).strip()+';')
    for index in table.indexes:
        lines.append(str(CreateIndex(index).compile(dialect=dialect)).strip()+';')
    lines.append('')
out=ROOT/'docs/schema.mysql.sql'
out.write_text('\n'.join(lines),encoding='utf-8')
print(out)
