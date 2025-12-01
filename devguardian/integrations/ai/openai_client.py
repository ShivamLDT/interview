import os
from typing import Optional, Dict, Any, List
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import PydanticOutputParser
from pydantic import BaseModel, Field
from devguardian.utils.logger import get_logger

logger = get_logger(__name__)


class SchemaField(BaseModel):
    """Schema field definition."""
    name: str = Field(description="Field name")
    type: str = Field(description="Field type (string, integer, boolean, array, object)")
    required: bool = Field(description="Whether field is required")
    description: Optional[str] = Field(None, description="Field description")
    constraints: Optional[Dict[str, Any]] = Field(None, description="Field constraints (min, max, pattern, etc.)")


class InferredSchema(BaseModel):
    """Inferred API schema."""
    required_fields: List[SchemaField] = Field(description="Required fields")
    optional_fields: List[SchemaField] = Field(description="Optional fields")
    response_schema: Optional[Dict[str, Any]] = Field(None, description="Response schema structure")


class PayloadTestCase(BaseModel):
    """Generated test case payload."""
    name: str = Field(description="Test case name")
    payload: Dict[str, Any] = Field(description="Test payload")
    expected_status: int = Field(description="Expected HTTP status code")
    test_type: str = Field(description="Test type (valid, invalid, edge, security)")
    description: Optional[str] = Field(None, description="Test case description")


class PayloadTestSuite(BaseModel):
    """Generated test suite."""
    test_cases: List[PayloadTestCase] = Field(description="List of test cases")


class AIClient:
    """AI client for schema inference and payload generation."""
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "gpt-3.5-turbo",
        temperature: float = 0.7,
    ):
        """Initialize AI client.
        
        Args:
            api_key: OpenAI API key. If None, reads from OPENAI_API_KEY env var.
            model: Model name to use.
            temperature: Model temperature.
        """
        api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OpenAI API key required. Set OPENAI_API_KEY env var or pass api_key parameter.")
        
        self.llm = ChatOpenAI(
            model=model,
            temperature=temperature,
            openai_api_key=api_key,
        )
        self.model = model
    
    async def infer_schema(
        self,
        endpoint_path: str,
        method: str,
        error_messages: List[str],
        successful_responses: List[Dict[str, Any]],
    ) -> InferredSchema:
        """Infer API schema from error messages and responses.
        
        Args:
            endpoint_path: API endpoint path.
            method: HTTP method.
            error_messages: List of error messages from failed requests.
            successful_responses: List of successful response bodies.
            
        Returns:
            InferredSchema instance.
        """
        parser = PydanticOutputParser(pydantic_object=InferredSchema)
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are an expert API schema analyzer. Analyze error messages and successful responses 
            to infer the complete API schema including required fields, optional fields, types, and constraints.
            
            {format_instructions}"""),
            ("human", """Analyze the following API endpoint and infer its schema:

Endpoint: {method} {endpoint_path}

Error Messages (from failed requests):
{error_messages}

Successful Responses:
{successful_responses}

Infer the complete schema including:
1. Required fields (fields mentioned in error messages as missing)
2. Optional fields (fields that appear in successful responses but weren't required)
3. Field types (inferred from error messages and response data)
4. Constraints (min/max, patterns, etc. from error messages)
5. Response schema structure

Return the inferred schema in the specified format."""),
        ])
        
        chain = prompt | self.llm | parser
        
        error_text = "\n".join([f"- {msg}" for msg in error_messages]) if error_messages else "None"
        response_text = "\n".join([f"- {resp}" for resp in successful_responses]) if successful_responses else "None"
        
        try:
            result = await chain.ainvoke({
                "endpoint_path": endpoint_path,
                "method": method,
                "error_messages": error_text,
                "successful_responses": response_text,
                "format_instructions": parser.get_format_instructions(),
            })
            return result
        except Exception as e:
            logger.error(f"AI schema inference failed: {e}")
            # Return minimal schema on error
            return InferredSchema(required_fields=[], optional_fields=[], response_schema={})
    
    async def generate_test_payloads(
        self,
        endpoint_path: str,
        method: str,
        schema: InferredSchema,
        test_types: List[str] = None,
    ) -> PayloadTestSuite:
        """Generate comprehensive test payloads for an endpoint.
        
        Args:
            endpoint_path: API endpoint path.
            method: HTTP method.
            schema: Inferred schema.
            test_types: Types of tests to generate (valid, invalid, edge, security).
            
        Returns:
            PayloadTestSuite with generated test cases.
        """
        if test_types is None:
            test_types = ["valid", "invalid", "edge", "security"]
        
        parser = PydanticOutputParser(pydantic_object=PayloadTestSuite)
        
        prompt = ChatPromptTemplate.from_messages([
            ("system", """You are an expert test case generator. Generate comprehensive test payloads for API endpoints.
            
            Generate test cases covering:
            - Valid minimal payloads (only required fields)
            - Valid complete payloads (all fields)
            - Invalid payloads (missing required, wrong types)
            - Edge cases (boundary values, nulls, empty strings)
            - Security tests (SQL injection, XSS, command injection patterns)
            
            {format_instructions}"""),
            ("human", """Generate test payloads for:

Endpoint: {method} {endpoint_path}

Schema:
Required Fields: {required_fields}
Optional Fields: {optional_fields}

Generate comprehensive test cases for: {test_types}

Return test cases in the specified format."""),
        ])
        
        chain = prompt | self.llm | parser
        
        required_text = "\n".join([f"- {f.name} ({f.type}): {f.description or 'No description'}" for f in schema.required_fields])
        optional_text = "\n".join([f"- {f.name} ({f.type}): {f.description or 'No description'}" for f in schema.optional_fields])
        
        try:
            result = await chain.ainvoke({
                "endpoint_path": endpoint_path,
                "method": method,
                "required_fields": required_text or "None",
                "optional_fields": optional_text or "None",
                "test_types": ", ".join(test_types),
                "format_instructions": parser.get_format_instructions(),
            })
            return result
        except Exception as e:
            logger.error(f"AI payload generation failed: {e}")
            return PayloadTestSuite(test_cases=[])

