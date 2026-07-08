from fastapi import APIRouter, Depends, HTTPException
from typing import Dict, Any, List
from decimal import Decimal, ROUND_HALF_UP
from app.services.cache import get_revenue_summary
from app.services.reservations import list_properties
from app.core.auth import authenticate_request as get_current_user

router = APIRouter()


@router.get("/dashboard/properties")
async def get_dashboard_properties(
    current_user: dict = Depends(get_current_user)
) -> List[Dict[str, Any]]:
    """
    Return only the properties owned by the authenticated user's tenant.

    Previously the frontend rendered a hardcoded list of every property, so a
    client could see (and select) properties belonging to other tenants. The
    property list must be derived server-side from the caller's tenant_id.
    """
    tenant_id = getattr(current_user, "tenant_id", "default_tenant") or "default_tenant"
    return await list_properties(tenant_id)

@router.get("/dashboard/summary")
async def get_dashboard_summary(
    property_id: str,
    current_user: dict = Depends(get_current_user)
) -> Dict[str, Any]:
    
    tenant_id = getattr(current_user, "tenant_id", "default_tenant") or "default_tenant"
    
    revenue_data = await get_revenue_summary(property_id, tenant_id)
    
    # ACCURACY: Never convert monetary values through binary float — that
    # introduces rounding errors (e.g. 333.333 + 333.333 + 333.334 was not
    # summing to exactly 1000.00). Keep it as an exact Decimal and round to
    # cents (2 dp) with banker-safe HALF_UP rounding before returning.
    total_revenue = Decimal(str(revenue_data['total'])).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    
    return {
        "property_id": revenue_data['property_id'],
        "total_revenue": str(total_revenue),
        "currency": revenue_data['currency'],
        "reservations_count": revenue_data['count']
    }
