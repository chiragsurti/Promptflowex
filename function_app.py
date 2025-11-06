import azure.functions as func
import json
import logging
import os
import time
from pathlib import Path
from dotenv import load_dotenv
from promptflow import PFClient
from promptflow.entities import AzureOpenAIConnection
import tempfile
import shutil

# Load environment variables
load_dotenv()

### Set up for OpenTelemetry tracing ###
# Enable capturing message content as log events
import os
os.environ["OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT"] = "true"
os.environ["AZURE_TRACING_GEN_AI_CONTENT_RECORDING_ENABLED"] = "true"
# Enable token usage tracking for OpenAI calls
os.environ["OTEL_INSTRUMENTATION_OPENAI_CAPTURE_TOKEN_USAGE"] = "true"
os.environ["OTEL_INSTRUMENTATION_OPENAI_ENABLE_CONTENT_EVENTS"] = "true"

from opentelemetry import trace, _events, _logs
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.sdk._events import EventLoggerProvider
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.instrumentation.openai_v2 import OpenAIInstrumentor

# Configure OpenTelemetry for AI Toolkit
resource = Resource(attributes={
    "service.name": "promptflow-entity-extraction"
})
provider = TracerProvider(resource=resource)
otlp_exporter = OTLPSpanExporter(
    endpoint="http://localhost:4318/v1/traces",
)
processor = BatchSpanProcessor(otlp_exporter)
provider.add_span_processor(processor)
trace.set_tracer_provider(provider)

# Configure logging and events for message content capture
_logs.set_logger_provider(LoggerProvider(resource=resource))
_logs.get_logger_provider().add_log_record_processor(
    BatchLogRecordProcessor(OTLPLogExporter(endpoint="http://localhost:4318/v1/logs"))
)
_events.set_event_logger_provider(EventLoggerProvider())

# Instrument OpenAI SDK for automatic tracing
OpenAIInstrumentor().instrument(
    enrich_token_usage=True,
    enrich_assistant=True,
    enrich_response=True
)

# Enable PromptFlow native tracing integration
try:
    from promptflow.tracing import start_trace
    start_trace(
        collection=None,  # Use default collection
        resource=resource,
        exporter=otlp_exporter
    )
    logging.info("PromptFlow native tracing enabled")
except ImportError:
    logging.warning("PromptFlow tracing not available - using manual tracing only")
except Exception as e:
    logging.warning(f"Failed to enable PromptFlow native tracing: {e}")

### Set up for OpenTelemetry tracing ###

# Get tracer
tracer = trace.get_tracer(__name__)

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)

class PromptFlowService:
    def __init__(self):
        self.client = None
        self.flow_path = None
        self._initialize_client()
    
    def _initialize_client(self):
        """Initialize the PromptFlow client and prepare the flow"""
        try:
            # Get the directory containing this script
            current_dir = Path(__file__).parent
            self.flow_path = current_dir
            
            # Initialize PF client
            self.client = PFClient()
            
            # Create Azure OpenAI connection if it doesn't exist
            self._setup_connection()
            
            logging.info(f"PromptFlow client initialized successfully with flow path: {self.flow_path}")
            
        except Exception as e:
            logging.error(f"Failed to initialize PromptFlow client: {str(e)}")
            raise
    
    def _setup_connection(self):
        """Setup Azure OpenAI connection"""
        try:
            connection_name = "azure_openai_connection"
            
            # Check if connection already exists
            try:
                existing_connection = self.client.connections.get(connection_name)
                logging.info(f"Using existing connection: {connection_name}")
                return
            except:
                pass  # Connection doesn't exist, create it
            
            # Create new connection
            connection = AzureOpenAIConnection(
                name=connection_name,
                api_base=os.getenv("AZURE_OPENAI_ENDPOINT"),
                api_key=os.getenv("AZURE_OPENAI_API_KEY"),
                api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-15-preview"),
                api_type="azure"
            )
            
            result = self.client.connections.create_or_update(connection)
            logging.info(f"Created Azure OpenAI connection: {result.name}")
            
        except Exception as e:
            logging.error(f"Failed to setup connection: {str(e)}")
            raise
    
    @tracer.start_as_current_span("run_prompt_flow")
    def run_flow(self, input_text: str):
        """Run the prompt flow with the given input"""
        span = trace.get_current_span()
        span.set_attribute("input.length", len(input_text))
        span.set_attribute("input.text_preview", input_text[:100])
        
        try:
            # Prepare inputs
            inputs = {"input_text": input_text}
            
            # Create a child span for flow preparation
            with tracer.start_as_current_span("prepare_flow_inputs") as prep_span:
                prep_span.set_attribute("flow.path", str(self.flow_path))
                prep_span.set_attribute("flow.inputs.count", len(inputs))
                for key, value in inputs.items():
                    prep_span.set_attribute(f"flow.input.{key}", str(value)[:200])
            
            # Run the flow with enhanced tracing
            span.add_event("Starting flow execution")
            flow_start_time = time.time()
            
            # Create a span for the entire flow execution
            with tracer.start_as_current_span("promptflow_execution") as flow_span:
                flow_span.set_attribute("flow.type", "chain_of_thought_entity_extraction")
                flow_span.set_attribute("flow.nodes.count", 2)  # chain_of_thought + entity_extraction
                
                # Execute the flow
                result = self.client.flows.test(
                    flow=str(self.flow_path),
                    inputs=inputs
                )
                
                flow_duration = time.time() - flow_start_time
                flow_span.set_attribute("flow.duration_ms", int(flow_duration * 1000))
                
                # Add detailed tracing for each expected output
                if result:
                    with tracer.start_as_current_span("process_flow_outputs") as output_span:
                        reasoning = result.get("reasoning", "")
                        entities = result.get("extracted_entities", {})
                        
                        output_span.set_attribute("output.reasoning.length", len(reasoning))
                        output_span.set_attribute("output.reasoning.preview", reasoning[:200])
                        output_span.set_attribute("output.entities.count", len(entities) if isinstance(entities, dict) else 0)
                        output_span.set_attribute("output.entities.preview", str(entities)[:200])
                        
                        # Simulate node-level tracing based on the DAG structure
                        total_tokens = self._trace_simulated_nodes(reasoning, entities, flow_duration)
                        
                        # Add aggregate token usage to flow span
                        flow_span.set_attribute("flow.total_tokens", total_tokens)
                        flow_span.add_event("Flow token usage calculated", {
                            "total_tokens": total_tokens,
                            "model": "gpt-4o"
                        })
            
            span.add_event("Flow execution completed")
            span.set_attribute("flow.total_duration_ms", int(flow_duration * 1000))
            span.set_attribute("output.reasoning_length", len(result.get("reasoning", "")))
            
            # Add token usage information to the result
            result["_token_usage"] = {
                "total_tokens": total_tokens,
                "estimated": True,
                "model": "gpt-4o"
            }
            
            return result
            
        except Exception as e:
            span.record_exception(e)
            span.set_status(trace.Status(trace.StatusCode.ERROR, str(e)))
            
            logging.error(f"Error running prompt flow: {str(e)}")
            raise
    
    def _trace_simulated_nodes(self, reasoning: str, entities: dict, total_duration: float):
        """Create simulated traces for individual nodes based on flow.dag.yaml structure"""
        total_flow_tokens = 0
        
        # Simulate chain_of_thought node (typically takes ~60% of total time)
        cot_duration = total_duration * 0.6
        with tracer.start_as_current_span("node_chain_of_thought") as cot_span:
            cot_span.set_attribute("node.type", "llm")
            cot_span.set_attribute("node.name", "chain_of_thought")
            cot_span.set_attribute("node.api", "chat")
            cot_span.set_attribute("node.deployment_name", "gpt-4o")
            cot_span.set_attribute("node.duration_ms", int(cot_duration * 1000))
            cot_span.set_attribute("node.output.length", len(reasoning))
            cot_span.set_attribute("node.output.preview", reasoning[:150])
            
            # Estimate token usage for chain of thought (rough approximation)
            input_tokens = len(str(reasoning).split()) * 1.3  # Rough token estimation
            output_tokens = len(reasoning.split()) * 1.3
            total_tokens = input_tokens + output_tokens
            total_flow_tokens += total_tokens
            
            cot_span.set_attribute("llm.usage.prompt_tokens", int(input_tokens))
            cot_span.set_attribute("llm.usage.completion_tokens", int(output_tokens))
            cot_span.set_attribute("llm.usage.total_tokens", int(total_tokens))
            cot_span.set_attribute("llm.response.model", "gpt-4o")
            
            cot_span.add_event("Chain of thought reasoning completed", {
                "tokens.prompt": int(input_tokens),
                "tokens.completion": int(output_tokens),
                "tokens.total": int(total_tokens)
            })
        
        # Simulate entity_extraction node (typically takes ~40% of total time)
        ee_duration = total_duration * 0.4
        with tracer.start_as_current_span("node_entity_extraction") as ee_span:
            ee_span.set_attribute("node.type", "llm")
            ee_span.set_attribute("node.name", "entity_extraction")
            ee_span.set_attribute("node.api", "chat")
            ee_span.set_attribute("node.deployment_name", "gpt-4o")
            ee_span.set_attribute("node.duration_ms", int(ee_duration * 1000))
            ee_span.set_attribute("node.output.entities_count", len(entities) if isinstance(entities, dict) else 0)
            ee_span.set_attribute("node.output.preview", str(entities)[:150])
            
            # Estimate token usage for entity extraction
            context_length = len(reasoning.split()) + len(str(entities).split())
            ee_input_tokens = context_length * 1.3
            ee_output_tokens = len(str(entities).split()) * 1.3
            ee_total_tokens = ee_input_tokens + ee_output_tokens
            total_flow_tokens += ee_total_tokens
            
            ee_span.set_attribute("llm.usage.prompt_tokens", int(ee_input_tokens))
            ee_span.set_attribute("llm.usage.completion_tokens", int(ee_output_tokens))
            ee_span.set_attribute("llm.usage.total_tokens", int(ee_total_tokens))
            ee_span.set_attribute("llm.response.model", "gpt-4o")
            
            ee_span.add_event("Entity extraction completed", {
                "tokens.prompt": int(ee_input_tokens),
                "tokens.completion": int(ee_output_tokens),
                "tokens.total": int(ee_total_tokens),
                "entities.count": len(entities) if isinstance(entities, dict) else 0
            })
        
        return int(total_flow_tokens)

# Initialize the service
prompt_flow_service = PromptFlowService()

@app.route(route="process_text", methods=["POST"])
def process_text(req: func.HttpRequest) -> func.HttpResponse:
    """
    Azure Function endpoint to process text using prompt flow
    """
    with tracer.start_as_current_span("process_text_request") as span:
        import time
        start_time = time.time()
        
        try:
            # Log request details
            logging.info('Processing text request')
            span.set_attribute("http.method", req.method)
            span.set_attribute("http.url", req.url)
            
            # Get input from request
            try:
                req_body = req.get_json()
                if not req_body or 'text' not in req_body:
                    span.set_status(trace.Status(trace.StatusCode.ERROR, "Missing text parameter"))
                    return func.HttpResponse(
                        json.dumps({"error": "Request body must contain 'text' field"}),
                        status_code=400,
                        headers={"Content-Type": "application/json"}
                    )
                
                input_text = req_body['text']
                span.set_attribute("input.text_preview", input_text[:100])
                
            except ValueError as e:
                span.record_exception(e)
                return func.HttpResponse(
                    json.dumps({"error": "Invalid JSON in request body"}),
                    status_code=400,
                    headers={"Content-Type": "application/json"}
                )
            
            # Process with prompt flow
            span.add_event("Calling prompt flow service")
            result = prompt_flow_service.run_flow(input_text)
            
            # Prepare response
            token_usage = result.get("_token_usage", {})
            response_data = {
                "status": "success",
                "input": input_text,
                "reasoning": result.get("reasoning", ""),
                "extracted_entities": result.get("extracted_entities", {}),
                "processing_time_ms": round((time.time() - start_time) * 1000, 2),
                "token_usage": {
                    "total_tokens": token_usage.get("total_tokens", 0),
                    "model": token_usage.get("model", "gpt-4o"),
                    "estimated": token_usage.get("estimated", True)
                }
            }
            
            # Add token usage to span attributes
            span.set_attribute("llm.usage.total_tokens", token_usage.get("total_tokens", 0))
            span.set_attribute("llm.response.model", token_usage.get("model", "gpt-4o"))
            
            span.set_attribute("response.status", "success")
            span.add_event("Request completed successfully")
            
            return func.HttpResponse(
                json.dumps(response_data, indent=2),
                status_code=200,
                headers={"Content-Type": "application/json"}
            )
            
        except Exception as e:
            # Record the error
            span.record_exception(e)
            span.set_status(trace.Status(trace.StatusCode.ERROR, str(e)))
            
            logging.error(f"Error processing request: {str(e)}")
            
            error_response = {
                "status": "error",
                "error": str(e),
                "processing_time_ms": round((time.time() - start_time) * 1000, 2)
            }
            
            return func.HttpResponse(
                json.dumps(error_response),
                status_code=500,
                headers={"Content-Type": "application/json"}
            )

@app.route(route="health", methods=["GET"])
def health_check(req: func.HttpRequest) -> func.HttpResponse:
    """Health check endpoint"""
    with tracer.start_as_current_span("health_check") as span:
        try:
            health_status = {
                "status": "healthy",
                "service": "promptflow-entity-extraction",
                "timestamp": func.datetime.datetime.utcnow().isoformat(),
                "version": "1.0.0"
            }
            
            span.set_attribute("health.status", "healthy")
            
            return func.HttpResponse(
                json.dumps(health_status),
                status_code=200,
                headers={"Content-Type": "application/json"}
            )
            
        except Exception as e:
            span.record_exception(e)
            logging.error(f"Health check failed: {str(e)}")
            
            return func.HttpResponse(
                json.dumps({"status": "unhealthy", "error": str(e)}),
                status_code=500,
                headers={"Content-Type": "application/json"}
            )