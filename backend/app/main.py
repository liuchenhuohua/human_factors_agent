import os
from contextlib import asynccontextmanager

os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.adapters.openai_problem_framer import OpenAIProblemFramer
from app.adapters.decision_package_exporter import DecisionPackageExporter
from app.adapters.llm_generator import StructuredGenerator
from app.adapters.openai_chat_completions import OpenAIChatCompletionsGenerator
from app.adapters.openai_responses import OpenAIResponsesGenerator
from app.adapters.crossref_search import CrossrefLiteratureSearch
from app.adapters.evidence_planner import OpenAIEvidencePlanner, RuleBasedEvidencePlanner
from app.adapters.evidence_synthesis import (
    OpenAIEvidenceAppraiser,
    OpenAIEvidenceSynthesizer,
    RuleBasedEvidenceAppraiser,
    RuleBasedEvidenceSynthesizer,
)
from app.adapters.experiment_designer import (
    OpenAIExperimentDesigner,
    RuleBasedExperimentDesigner,
)
from app.adapters.data_contract_builder import (
    CsvDataTemplateRenderer,
    RuleBasedDataContractBuilder,
)
from app.adapters.csv_dataset_validator import CsvDatasetValidator
from app.adapters.scipy_analysis_engine import ScipyAnalysisEngine
from app.adapters.recommendation_generator import (
    OpenAIRecommendationGenerator,
    RuleBasedRecommendationGenerator,
)
from app.adapters.evidence_extractor import (
    OpenAIEvidenceExtractor,
    RuleBasedEvidenceExtractor,
)
from app.adapters.local_document_storage import ObjectDocumentStorage
from app.adapters.local_dataset_storage import ObjectDatasetStorage
from app.adapters.problem_framer import RuleBasedProblemFramer
from app.adapters.pypdf_parser import PypdfTextExtractor
from app.adapters.power_calculator import StatsmodelsPowerCalculator
from app.background_jobs import BackgroundJobManager
from app.checkpoint_runtime import build_checkpoint_runtime
from app.config import Settings, settings
from app.domain.ports import ProblemFramer
from app.persistence import build_persistence
from app.workflows.project_cleanup import ProjectResourceCleaner
from app.storage_runtime import build_object_storage_runtime
from app.transport.evidence_http import create_evidence_router
from app.transport.dataset_http import create_dataset_router
from app.transport.analysis_http import create_analysis_router
from app.transport.recommendation_http import create_recommendation_router
from app.transport.experiment_http import create_experiment_router
from app.transport.preparation_http import create_preparation_router
from app.transport.http import create_router
from app.transport.workspace_http import create_workspace_router
from app.transport.identity_http import IdentityHttp, create_identity_router
from app.transport.job_http import create_job_router
from app.transport.project_revision_http import (
    ProjectEtagMiddleware,
    ProjectRevisionHttp,
)
from app.workflows.evidence_workflow import EvidenceWorkflow
from app.workflows.dataset_workflow import DatasetWorkflow
from app.workflows.analysis_workflow import AnalysisWorkflow
from app.workflows.recommendation_workflow import RecommendationWorkflow
from app.workflows.experiment_workflow import ExperimentWorkflow
from app.workflows.preparation_workflow import PreparationWorkflow
from app.workflows.project_workflow import ProjectWorkflow
from app.workflows.workspace_workflow import ProjectWorkspaceWorkflow
from app.workflows.identity_workflow import IdentityWorkflow
from app.workflows.migration_job_workflow import MigrationJobWorkflow
from app.workflows.project_revision_workflow import ProjectRevisionWorkflow


def build_problem_framer(
    app_settings: Settings,
) -> tuple[ProblemFramer, StructuredGenerator | None]:
    api_key = (
        app_settings.llm_api_key.get_secret_value()
        if app_settings.llm_api_key is not None
        else None
    )
    if app_settings.llm_api_mode == "chat_completions":
        generator: StructuredGenerator = OpenAIChatCompletionsGenerator(
            api_key=api_key,
            model=app_settings.llm_model,
            base_url=app_settings.llm_base_url,
            structured_output_mode=app_settings.llm_structured_output_mode,
            timeout_seconds=app_settings.llm_timeout_seconds,
        )
        return OpenAIProblemFramer(generator), generator
    if api_key is None:
        return RuleBasedProblemFramer(), None
    generator = OpenAIResponsesGenerator(
        api_key=api_key,
        model=app_settings.llm_model,
        base_url=app_settings.llm_base_url,
        timeout_seconds=app_settings.llm_timeout_seconds,
    )
    return OpenAIProblemFramer(generator), generator


def create_app(app_settings: Settings = settings) -> FastAPI:
    persistence = build_persistence(app_settings)
    store = persistence.project_store
    evidence_store = persistence.evidence_store
    experiment_store = persistence.experiment_store
    preparation_store = persistence.preparation_store
    dataset_store = persistence.dataset_store
    analysis_store = persistence.analysis_store
    recommendation_store = persistence.recommendation_store
    identity_workflow = IdentityWorkflow(
        persistence.identity_store,
        session_hours=app_settings.session_hours,
    )
    identity_http = IdentityHttp(identity_workflow)
    try:
        storage_runtime = build_object_storage_runtime(app_settings)
    except Exception:
        persistence.close()
        raise
    try:
        checkpoint_runtime = build_checkpoint_runtime(app_settings)
    except Exception:
        storage_runtime.close()
        persistence.close()
        raise
    try:
        job_manager = BackgroundJobManager(
            max_workers=app_settings.background_job_workers,
            store=persistence.background_job_store,
            lease_seconds=app_settings.background_job_lease_seconds,
            poll_seconds=app_settings.background_job_poll_seconds,
        )
    except Exception:
        checkpoint_runtime.close()
        storage_runtime.close()
        persistence.close()
        raise
    checkpointer = checkpoint_runtime.saver
    framer, model_generator = build_problem_framer(app_settings)
    workflow = ProjectWorkflow(framer, store, checkpointer)
    evidence_planner = (
        OpenAIEvidencePlanner(model_generator)
        if model_generator is not None
        else RuleBasedEvidencePlanner()
    )
    literature_search = CrossrefLiteratureSearch(
        base_url=app_settings.crossref_base_url,
        timeout_seconds=app_settings.crossref_timeout_seconds,
        mailto=app_settings.crossref_mailto,
    )
    evidence_extractor = (
        OpenAIEvidenceExtractor(model_generator)
        if model_generator is not None
        else RuleBasedEvidenceExtractor()
    )
    evidence_appraiser = (
        OpenAIEvidenceAppraiser(model_generator)
        if model_generator is not None
        else RuleBasedEvidenceAppraiser()
    )
    evidence_synthesizer = (
        OpenAIEvidenceSynthesizer(model_generator)
        if model_generator is not None
        else RuleBasedEvidenceSynthesizer()
    )
    evidence_workflow = EvidenceWorkflow(
        evidence_planner,
        literature_search,
        store,
        evidence_store,
        ObjectDocumentStorage(storage_runtime.documents),
        PypdfTextExtractor(app_settings.max_pdf_pages),
        evidence_extractor,
        evidence_appraiser,
        evidence_synthesizer,
        checkpointer=checkpointer,
        max_upload_bytes=app_settings.max_pdf_upload_mb * 1024 * 1024,
    )
    experiment_designer = (
        OpenAIExperimentDesigner(model_generator)
        if model_generator is not None
        else RuleBasedExperimentDesigner()
    )
    experiment_workflow = ExperimentWorkflow(
        experiment_designer,
        store,
        evidence_store,
        experiment_store,
    )
    preparation_workflow = PreparationWorkflow(
        StatsmodelsPowerCalculator(),
        RuleBasedDataContractBuilder(),
        CsvDataTemplateRenderer(),
        experiment_store,
        preparation_store,
    )
    dataset_workflow = DatasetWorkflow(
        CsvDatasetValidator(),
        ObjectDatasetStorage(storage_runtime.datasets),
        dataset_store,
        preparation_workflow,
        max_upload_bytes=app_settings.max_csv_upload_mb * 1024 * 1024,
    )
    analysis_workflow = AnalysisWorkflow(
        ScipyAnalysisEngine(),
        analysis_store,
        experiment_store,
        preparation_workflow,
        dataset_workflow,
    )
    recommendation_generator = (
        OpenAIRecommendationGenerator(model_generator)
        if model_generator is not None
        else RuleBasedRecommendationGenerator()
    )
    recommendation_workflow = RecommendationWorkflow(
        recommendation_generator,
        recommendation_store,
        evidence_store,
        experiment_store,
        analysis_workflow,
    )
    workspace_workflow = ProjectWorkspaceWorkflow(
        workflow,
        evidence_workflow,
        experiment_workflow,
        preparation_workflow,
        dataset_workflow,
        analysis_workflow,
        recommendation_workflow,
        project_purger=persistence.project_purger,
        project_resources=ProjectResourceCleaner(
            storage_runtime.documents,
            storage_runtime.datasets,
            checkpointer,
        ),
    )
    revision_workflow = ProjectRevisionWorkflow(workspace_workflow)
    revision_http = ProjectRevisionHttp(
        revision_workflow,
        persistence.project_write_lock,
    )
    migration_job_workflow = MigrationJobWorkflow(
        job_manager,
        domain_database_path=(
            None if app_settings.database_url is not None else app_settings.database_path
        ),
        checkpoint_database_path=app_settings.checkpoint_database_path,
        document_storage=storage_runtime.documents,
        dataset_storage=storage_runtime.datasets,
        export_root=app_settings.migration_export_path,
        orphan_grace_hours=app_settings.migration_orphan_grace_hours,
        result_retention_days=app_settings.migration_result_retention_days,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        try:
            yield
        finally:
            job_manager.close()
            checkpoint_runtime.close()
            storage_runtime.close()
            persistence.close()
            if model_generator is not None:
                model_generator.close()
            literature_search.close()

    application = FastAPI(
        title=app_settings.app_name,
        version="0.30.0",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["ETag"],
    )
    application.add_middleware(
        ProjectEtagMiddleware,
        workflow=revision_workflow,
    )
    secured = [
        Depends(identity_http.require_project_access),
        Depends(revision_http.require_current_revision),
    ]
    application.include_router(
        create_identity_router(identity_workflow, identity_http, workflow),
        prefix="/api",
    )
    application.include_router(
        create_job_router(migration_job_workflow, identity_http),
        prefix="/api",
    )
    application.include_router(
        create_router(
            workflow,
            identity_workflow,
            identity_http,
            revision_http,
        ),
        prefix="/api",
    )
    application.include_router(
        create_evidence_router(evidence_workflow),
        prefix="/api",
        dependencies=secured,
    )
    application.include_router(
        create_experiment_router(experiment_workflow),
        prefix="/api",
        dependencies=secured,
    )
    application.include_router(
        create_preparation_router(preparation_workflow),
        prefix="/api",
        dependencies=secured,
    )
    application.include_router(
        create_dataset_router(dataset_workflow),
        prefix="/api",
        dependencies=secured,
    )
    application.include_router(
        create_analysis_router(analysis_workflow),
        prefix="/api",
        dependencies=secured,
    )
    application.include_router(
        create_recommendation_router(recommendation_workflow),
        prefix="/api",
        dependencies=secured,
    )
    application.include_router(
        create_workspace_router(
            workspace_workflow,
            DecisionPackageExporter(),
            identity_workflow,
            identity_http,
        ),
        prefix="/api",
        dependencies=secured,
    )
    return application


app = create_app()

