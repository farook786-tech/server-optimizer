from fastapi import APIRouter
from backend.app.api.routes.health import router as health_router
from backend.app.api.routes.auth import router as auth_router
from backend.app.api.routes.org import router as org_router
from backend.app.api.routes.servers import router as servers_router
from backend.app.api.routes.metrics import router as metrics_router
from backend.app.api.routes.observability import router as observability_router
from backend.app.api.routes.intelligence import router as intelligence_router
from backend.app.api.routes.digital_twin import router as digital_twin_router
from backend.app.api.routes.incidents import router as incidents_router
from backend.app.api.routes.recommendations import router as recommendations_router
from backend.app.api.routes.simulator import router as simulator_router
from backend.app.api.routes.orion import router as orion_router
from backend.app.api.routes.agent import router as agent_router
from backend.app.api.routes.system import router as system_router
from backend.app.api.routes.analytics import router as analytics_router
from backend.app.api.routes.integrations import router as integrations_router
from backend.app.api.routes.demo import router as demo_router
from backend.app.api.routes.saas import router as saas_router
from backend.app.api.routes.cybershield import router as cybershield_router

api_router = APIRouter()

# Register all platform API routers
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(org_router)
api_router.include_router(servers_router)
api_router.include_router(metrics_router)
api_router.include_router(observability_router)
api_router.include_router(intelligence_router)
api_router.include_router(digital_twin_router)
api_router.include_router(incidents_router)
api_router.include_router(recommendations_router)
api_router.include_router(simulator_router)
api_router.include_router(orion_router)
api_router.include_router(agent_router)
api_router.include_router(system_router)
api_router.include_router(analytics_router)
api_router.include_router(integrations_router)
api_router.include_router(demo_router)
api_router.include_router(saas_router)
api_router.include_router(cybershield_router)
