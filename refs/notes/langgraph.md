# langgraph
https://github.com/langchain-ai/langgraph @ c6335a4 · Licence: MIT; internal LICENSE files for checkpoint*, cli, langgraph, prebuilt, and sdk-py are MIT; JS example MIT with LangChain copyright.
Graph-based execution framework with checkpoint modes and interruptible resume.

## Taken
- Declare the persistence guarantee before depending on a previous stage: confirm the checkpoint mode actually used, and in resume tests interrupt between stages to observe behavior. `libs/langgraph/langgraph/types.py:99-105` → `implement graph`, since removed; no mode uses it now
- Preserve an already registered failure treatment when resuming: reapply completed task outputs and continue from the handler after the diary shows the failure was routed. `libs/langgraph/langgraph/pregel/_loop.py:853-887` → `implement graph`, since removed; no mode uses it now
- The default checkpoint mode is asynchronous; check the effective mode before claiming durability. `libs/langgraph/langgraph/pregel/main.py:2714-2715,3101-3105` → `implement graph`, since removed; no mode uses it now

## Avoided
- Do not insert or reorder questions in a paused stage whose resume depends on position: the node restarts from the beginning and answers are associated with task interrupt order. `libs/langgraph/langgraph/types.py:583-589,922-935`
