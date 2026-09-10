from langgraph.graph import StateGraph, START, END
from typing import TypedDict

class GraphState(TypedDict):
    input_text: str
    output_text: str

def uppercase_node(state: GraphState) -> GraphState:
    return {"output_text": state["input_text"].upper()}

def exclaim_node(state: GraphState) -> GraphState:
    return {"output_text": state["output_text"] + "!!!"}

builder = StateGraph(GraphState)
builder.add_node("uppercase", uppercase_node)
builder.add_node("exclaim", exclaim_node)
builder.add_edge(START, "uppercase")
builder.add_edge("uppercase", "exclaim")
builder.add_edge("exclaim", END)

graph = builder.compile()
result = graph.invoke({"input_text": "hello", "output_text": ""})
print(result)