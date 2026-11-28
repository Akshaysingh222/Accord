from accord.schemes.nssc import SCHEME as NSSC
from accord.schemes.nvs import SCHEME as NVS

SCHEMES = {s.id: s for s in (NVS, NSSC)}
