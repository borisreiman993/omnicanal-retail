from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    # Administracion tecnica de Django: solo superusuarios (no es el perfil Administrador comercial).
    path("admin-tecnico/", admin.site.urls),
    path("", include("core.urls")),
]

# Fotos de productos: se sirven desde la carpeta media/ tambien en produccion (suficiente para la demo).
urlpatterns += [
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
]

handler403 = "core.views.error_403"
