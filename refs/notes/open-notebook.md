# open-notebook
https://github.com/lfnovo/open-notebook @ 0c1e7ab · Licence: MIT

Open Notebook is a local markdown notebook with source-aware search.

## Taken

- Validate the search universe before querying. Check ID types and verify that all requested notebooks exist; report invalid scope, empty valid search, and whole-collection search separately.
  `open_notebook/domain/notebook.py:839–884,887–893`, `api/routers/search.py:25–45` → `investigate`

- Predict effects on shared sources before deletion. Show notes to delete, exclusive sources, and sources that remain linked to other notebooks; recalculate at execution time.
  `open_notebook/domain/notebook.py:181–225,253–300`, `api/routers/notebooks.py:448–468` → `memory`

- Filter search results by the sources of the target notebook before ordering and cutting, so results stay in the requested scope.
  → `investigate`

- Use repeatable chunks around markdown titles with token limits and overlap when storing sourced material.
  → `memory`

## Avoided

- Do not treat a final error in cascade deletion as proof that nothing happened. The routine deletes notes before sources and sessions in successive calls, so a later failure can leave partial deletion.
  `open_notebook/domain/notebook.py:253–287,299–332` → `memory`
