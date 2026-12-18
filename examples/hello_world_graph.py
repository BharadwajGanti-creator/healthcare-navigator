"""LangGraph learning spike — run explicitly, no import-time side effects."""

from __future__ import annotations

from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class GraphState(TypedDict):
    input_text: str
    output_text: str


def uppercase_node(state: GraphState) -> GraphState:
    return {"output_text": state["input_text"].upper()}


def exclaim_node(state: GraphState) -> GraphState:
    return {"output_text": state["output_text"] + "!!!"}


def build_graph():
    builder = StateGraph(GraphState)
    builder.add_node("uppercase", uppercase_node)
    builder.add_node("exclaim", exclaim_node)
    builder.add_edge(START, "uppercase")
    builder.add_edge("uppercase", "exclaim")
    builder.add_edge("exclaim", END)
    return builder.compile()


def main() -> None:
    graph = build_graph()
    result = graph.invoke({"input_text": "hello", "output_text": ""})
    print(result)


if __name__ == "__main__":
    main()
