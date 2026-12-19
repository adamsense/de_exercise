"""Dataset modules in load order. Add new ones here (see the add-data-source skill)."""

from . import bts_db1b, bts_ontime, bts_t100, faa_aip_grants, faa_enplanements, ourairports

SOURCES = [ourairports, faa_enplanements, faa_aip_grants, bts_t100, bts_ontime, bts_db1b]
