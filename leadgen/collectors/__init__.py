"""Сборщики. У каждого есть run(ctx); порядок здесь - порядок запуска."""
from . import booking, facebook, google_maps, instagram, osm, twogis, web

COLLECTORS = {
    "osm": osm.run,
    "google_maps": google_maps.run,
    "twogis": twogis.run,
    "booking": booking.run,
    "instagram": instagram.run,
    "facebook": facebook.run,
    "web": web.run,
}
