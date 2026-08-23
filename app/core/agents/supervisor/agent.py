from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from .prompt import MODEL_CHOICE, PROMPT

from app.core.utils import load_config
from app.core.session import setup_logger

logger = setup_logger(__name__)


def create_agent(llms, graph, llm_instance=None):
    """Configure and return a supervisor agent with decision-making logic for task routing.

    Note: uses plain JSON output (instead of OpenAI legacy function calling) so it
    works with any OpenAI-compatible provider, including DeepSeek.
    """

    llm = llm_instance if llm_instance is not None else llms[MODEL_CHOICE]
    config = load_config()
    members = config["supervisor"]["members"]
    options = ["FINISH"] + members

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", PROMPT),
            MessagesPlaceholder(variable_name="messages"),
            (
                "system",
                "Given the conversation above, who should act next?"
                " Or should we FINISH? Select one of: {options}\n"
                "Respond with ONLY a JSON object and no other text, in the exact form:"
                ' {{"next": "<selected option>"}}',
            ),
        ]
    ).partial(options=str(options), members=", ".join(members))

    return prompt | llm | JsonOutputParser()
