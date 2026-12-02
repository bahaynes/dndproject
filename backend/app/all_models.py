# Import all models to ensure they are registered with Base.metadata
from .modules.auth import models as auth_models
from .modules.characters import models as char_models
from .modules.items import models as item_models
from .modules.missions import models as mission_models
from .modules.sessions import models as session_models
from .modules.campaigns import models as campaign_models
from .modules.maps import models as map_models
from .modules.factions import models as faction_models
from .modules.ship import models as ship_models
from .modules.ledger import models as ledger_models
from .modules.oauth import models as oauth_models
from .modules.landing import models as landing_models
