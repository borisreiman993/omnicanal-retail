
"""Pruebas automatizadas de las mejoras de interfaz de OmniSport."""

from django.test import override_settings
from django.urls import reverse

from . import services
from .models import Pedido
from .tests import BaseDatos


class TestIndicadoresStockCritico(BaseDatos):
    """Validacion de los nuevos indicadores de stock critico."""

    def comprobar_contadores(self, total, bajo, umbral):
        respuesta = self.client.get(reverse("stock_critico"))

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context["total_alertas"], total)
        self.assertEqual(respuesta.context["bajo_umbral"], bajo)
        self.assertEqual(respuesta.context["en_umbral"], umbral)
        self.assertEqual(len(respuesta.context["existencias"]), total)
        self.assertEqual(total, bajo + umbral)

        return respuesta

    def test_contadores_clasifican_existencias_criticas(self):
        services.ajustar_inventario(
            self.bodeguero, self.p1.id, 3, "Prueba de indicadores"
        )

        self.client.force_login(self.bodeguero)

        respuesta = self.comprobar_contadores(2, 1, 1)

        self.assertContains(respuesta, "Bajo umbral")
        self.assertContains(respuesta, "En umbral")

    def test_indicadores_respetan_sucursal_del_bodeguero(self):
        services.ajustar_inventario(
            self.bodeguero_norte, self.p1.id, 3, "Prueba por sucursal"
        )

        self.client.force_login(self.bodeguero)
        respuesta = self.comprobar_contadores(1, 1, 0)

        self.assertTrue(
            all(
                e.sucursal_id == self.centro.id
                for e in respuesta.context["existencias"]
            )
        )

        self.client.force_login(self.bodeguero_norte)
        respuesta = self.comprobar_contadores(1, 0, 1)

        self.assertTrue(
            all(
                e.sucursal_id == self.norte.id
                for e in respuesta.context["existencias"]
            )
        )

    def test_administrador_visualiza_indicadores_consolidados(self):
        services.ajustar_inventario(
            self.bodeguero_norte, self.p1.id, 3, "Prueba consolidada"
        )

        self.client.force_login(self.admin)
        respuesta = self.comprobar_contadores(2, 1, 1)

        sucursales = {
            e.sucursal_id
            for e in respuesta.context["existencias"]
        }

        self.assertEqual(
            sucursales,
            {self.centro.id, self.norte.id}
        )

    def test_contadores_se_actualizan_tras_ajuste(self):
        self.client.force_login(self.bodeguero)

        self.comprobar_contadores(1, 1, 0)

        services.ajustar_inventario(
            self.bodeguero, self.p2.id, 3, "Prueba en umbral"
        )
        self.comprobar_contadores(1, 0, 1)

        services.ajustar_inventario(
            self.bodeguero, self.p2.id, 4, "Prueba sobre umbral"
        )
        respuesta = self.comprobar_contadores(0, 0, 0)
        self.assertContains(respuesta, "Sin alertas")

        services.ajustar_inventario(
            self.bodeguero, self.p2.id, 2, "Restauracion de prueba"
        )
        self.comprobar_contadores(1, 1, 0)

    def test_contadores_consideran_stock_reservado(self):
        self.client.force_login(self.bodeguero)
        self.comprobar_contadores(1, 1, 0)

        services.agregar_al_carrito(
            self.cliente, self.p1.id, 7
        )

        services.iniciar_compra(
            self.cliente, self.centro.id, "RETIRO"
        )

        self.refrescar(self.e1)

        self.assertEqual(self.e1.stock_registrado, 10)
        self.assertEqual(self.e1.stock_reservado, 7)

        self.comprobar_contadores(2, 1, 1)


@override_settings(PAGO_PROVEEDOR="simulado")
class TestIndicadorProgresoPedido(BaseDatos):
    """Validacion del indicador visual segun modalidad y estado."""

    def comprobar_etapas(self, pedido, etapas):
        self.client.force_login(self.cliente)

        nombres = dict(Pedido.ESTADOS)

        for posicion, estado in enumerate(etapas):
            with self.subTest(estado=estado):

                Pedido.objects.filter(pk=pedido.pk).update(
                    estado=estado
                )

                respuesta = self.client.get(
                    reverse("mi_pedido", args=[pedido.pk])
                )

                self.assertEqual(respuesta.status_code, 200)

                self.assertContains(
                    respuesta,
                    'class="pedido-etapa ',
                    count=len(etapas)
                )

                self.assertContains(
                    respuesta,
                    'aria-current="step"',
                    count=1
                )

                self.assertContains(
                    respuesta,
                    'class="pedido-etapa pedido-etapa-completa"',
                    count=posicion
                )

                self.assertContains(
                    respuesta,
                    'class="pedido-etapa pedido-etapa-pendiente"',
                    count=len(etapas) - posicion - 1
                )

                self.assertContains(
                    respuesta,
                    '<li class="pedido-etapa pedido-etapa-actual" '
                    'aria-current="step">'
                    '<span class="pedido-marca" aria-hidden="true">●</span>'
                    f'<strong>{nombres[estado]}</strong>'
                    '<small>Estado actual</small>'
                    '</li>',
                    html=True
                )

                if pedido.modalidad == "RETIRO":
                    self.assertNotContains(
                        respuesta,
                        "<strong>En envío</strong>",
                        html=True
                    )
                else:
                    self.assertContains(
                        respuesta,
                        "<strong>En envío</strong>",
                        html=True
                    )

    def test_retiro_muestra_cuatro_etapas(self):
        operacion = self.comprar(modalidad="RETIRO")

        operacion = services.procesar_pago(
            operacion.pk, modo="aprobar"
        )

        self.comprobar_etapas(
            operacion.venta.pedido,
            [
                Pedido.SOLICITADO,
                Pedido.EN_PREPARACION,
                Pedido.PREPARADO,
                Pedido.ENTREGADO,
            ]
        )

    def test_despacho_muestra_cinco_etapas(self):
        operacion = self.comprar(
            modalidad="DESPACHO",
            direccion="Calle de Prueba 123"
        )

        operacion = services.procesar_pago(
            operacion.pk, modo="aprobar"
        )

        self.comprobar_etapas(
            operacion.venta.pedido,
            [
                Pedido.SOLICITADO,
                Pedido.EN_PREPARACION,
                Pedido.PREPARADO,
                Pedido.EN_ENVIO,
                Pedido.ENTREGADO,
            ]
        )
