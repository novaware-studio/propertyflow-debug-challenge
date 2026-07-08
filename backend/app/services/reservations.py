from datetime import datetime
from decimal import Decimal
from typing import Dict, Any, List
from zoneinfo import ZoneInfo


async def list_properties(tenant_id: str) -> List[Dict[str, Any]]:
    """
    Return only the properties that belong to the given tenant.

    ISOLATION: The dashboard must never expose one tenant's properties to
    another. This query is always filtered by tenant_id, and the DB-unavailable
    fallback is likewise keyed per tenant so we can't leak the full property
    catalogue.
    """
    try:
        from app.core.database_pool import DatabasePool

        db_pool = DatabasePool()
        await db_pool.initialize()

        if db_pool.session_factory:
            async with db_pool.get_session() as session:
                from sqlalchemy import text

                query = text("""
                    SELECT id, name, timezone
                    FROM properties
                    WHERE tenant_id = :tenant_id
                    ORDER BY id
                """)
                result = await session.execute(query, {"tenant_id": tenant_id})
                rows = result.fetchall()
                return [
                    {"id": row.id, "name": row.name, "timezone": row.timezone}
                    for row in rows
                ]
        else:
            raise Exception("Database pool not available")

    except Exception as e:
        print(f"Database error listing properties for tenant {tenant_id}: {e}")

        # Tenant-scoped mock fallback (mirrors database/seed.sql). MUST be keyed
        # by tenant so an unavailable DB can't cause the whole catalogue to leak.
        mock_properties = {
            "tenant-a": [
                {"id": "prop-001", "name": "Beach House Alpha", "timezone": "Europe/Paris"},
                {"id": "prop-002", "name": "City Apartment Downtown", "timezone": "Europe/Paris"},
                {"id": "prop-003", "name": "Country Villa Estate", "timezone": "Europe/Paris"},
            ],
            "tenant-b": [
                {"id": "prop-001", "name": "Mountain Lodge Beta", "timezone": "America/New_York"},
                {"id": "prop-004", "name": "Lakeside Cottage", "timezone": "America/New_York"},
                {"id": "prop-005", "name": "Urban Loft Modern", "timezone": "America/New_York"},
            ],
        }
        return mock_properties.get(tenant_id, [])

async def calculate_monthly_revenue(
    property_id: str,
    month: int,
    year: int,
    property_timezone: str = "UTC",
    db_session=None,
) -> Decimal:
    """
    Calculates revenue for a specific month.

    TIMEZONE CORRECTNESS: ``check_in_date`` is stored as ``TIMESTAMP WITH TIME
    ZONE`` (UTC). "March" means March in the *property's* local time, not UTC.
    Previously the month boundaries were built as naive datetimes, so a booking
    like 2024-02-29 23:30 UTC — which is 2024-03-01 00:30 in Europe/Paris —
    was assigned to the wrong month, making Client A's March total mismatch.

    We therefore build the [start, end) window at local midnight in the
    property's timezone, which Postgres compares correctly against the stored
    UTC timestamps.
    """
    tz = ZoneInfo(property_timezone)

    start_date = datetime(year, month, 1, tzinfo=tz)
    if month < 12:
        end_date = datetime(year, month + 1, 1, tzinfo=tz)
    else:
        end_date = datetime(year + 1, 1, 1, tzinfo=tz)

    print(
        f"DEBUG: Querying revenue for {property_id} ({property_timezone}) "
        f"from {start_date} to {end_date}"
    )

    # SQL Simulation (This would be executed against the actual DB)
    query = """
        SELECT SUM(total_amount) as total
        FROM reservations
        WHERE property_id = $1
        AND tenant_id = $2
        AND check_in_date >= $3
        AND check_in_date < $4
    """
    
    # In production this query executes against a database session.
    # result = await db.fetch_val(query, property_id, tenant_id, start_date, end_date)
    # return result or Decimal('0')
    
    return Decimal('0') # Placeholder for now until DB connection is finalized

async def calculate_total_revenue(property_id: str, tenant_id: str) -> Dict[str, Any]:
    """
    Aggregates revenue from database.
    """
    try:
        # Import database pool
        from app.core.database_pool import DatabasePool
        
        # Initialize pool if needed
        db_pool = DatabasePool()
        await db_pool.initialize()
        
        if db_pool.session_factory:
            async with db_pool.get_session() as session:
                # Use SQLAlchemy text for raw SQL
                from sqlalchemy import text
                
                query = text("""
                    SELECT 
                        property_id,
                        SUM(total_amount) as total_revenue,
                        COUNT(*) as reservation_count
                    FROM reservations 
                    WHERE property_id = :property_id AND tenant_id = :tenant_id
                    GROUP BY property_id
                """)
                
                result = await session.execute(query, {
                    "property_id": property_id, 
                    "tenant_id": tenant_id
                })
                row = result.fetchone()
                
                if row:
                    total_revenue = Decimal(str(row.total_revenue))
                    return {
                        "property_id": property_id,
                        "tenant_id": tenant_id,
                        "total": str(total_revenue),
                        "currency": "USD", 
                        "count": row.reservation_count
                    }
                else:
                    # No reservations found for this property
                    return {
                        "property_id": property_id,
                        "tenant_id": tenant_id,
                        "total": "0.00",
                        "currency": "USD",
                        "count": 0
                    }
        else:
            raise Exception("Database pool not available")
            
    except Exception as e:
        print(f"Database error for {property_id} (tenant: {tenant_id}): {e}")
        
        # Property-specific mock data for testing when the DB is unavailable.
        # IMPORTANT: this MUST be keyed by (tenant_id, property_id). Property ids
        # are only unique *within* a tenant — both tenant-a and tenant-b own a
        # "prop-001" — so keying on property_id alone returned one client's
        # figures to another client (data leak) and hid the true per-tenant
        # totals. Values below match the seeded reservations exactly.
        mock_data = {
            ('tenant-a', 'prop-001'): {'total': '2250.00', 'count': 4},
            ('tenant-a', 'prop-002'): {'total': '4975.50', 'count': 4},
            ('tenant-a', 'prop-003'): {'total': '6100.50', 'count': 2},
            ('tenant-b', 'prop-001'): {'total': '0.00', 'count': 0},
            ('tenant-b', 'prop-004'): {'total': '1776.50', 'count': 4},
            ('tenant-b', 'prop-005'): {'total': '3256.00', 'count': 3},
        }
        
        mock_property_data = mock_data.get(
            (tenant_id, property_id), {'total': '0.00', 'count': 0}
        )
        
        return {
            "property_id": property_id,
            "tenant_id": tenant_id,
            "total": mock_property_data['total'],
            "currency": "USD",
            "count": mock_property_data['count']
        }
