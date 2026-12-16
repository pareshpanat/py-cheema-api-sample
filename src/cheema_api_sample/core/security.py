"""Who may do what: role checks on top of the sample's JWT auth (py-cheema-api 1.1.0).

``require_roles("staff", user=staff_auth, hierarchy=ROLES)`` lets a request through when its JWT has
``"roles": ["staff"]`` or a role that includes staff (``admin``). No token answers 401; a token
without the role answers 403, is logged as ``auth.forbidden`` and lands in the audit log.
"""

from __future__ import annotations

from cheema import Depends, RoleHierarchy, jwt_auth, require_roles

from cheema_api_sample.core.config import settings

JWT_ISSUER = "cheema-demo"

staff_auth = jwt_auth(settings.JWT_SECRET, issuer=JWT_ISSUER)

# admin includes staff, staff includes viewer.
ROLES = RoleHierarchy({"admin": ["staff"], "staff": ["viewer"]})

StaffUser = Depends(require_roles("staff", user=staff_auth, hierarchy=ROLES))
