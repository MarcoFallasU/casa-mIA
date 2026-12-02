"""Cuenta entradas y salidas según las zonas que toca cada persona.

Regla (cada persona se sigue por separado):

- Cuando una persona toca la zona de afuera o la de adentro, queda "en proceso"
  y se anota cuál de las dos tocó primero.
- Empezó en la de afuera, toca la de adentro y deja de tocar la de afuera: ENTRADA (+1).
- Empezó en la de adentro, toca la de afuera y deja de tocar la de adentro: SALIDA (-1).
- Tocar cualquier otra zona (la del medio) o ninguna no cambia nada.

Después de un evento, la persona queda "en proceso" empezando en la zona donde
está ahora. Así, si alguien entra y se devuelve, se cuenta la entrada y luego la salida.

Dos protecciones contra los saltos de la detección (los pies de una persona
pueden brincar de una zona a otra aunque ella esté quieta):

- Confirmación: la persona tiene que quedarse en la zona nueva `confirmar_s`
  segundos antes de que se cuente. Si se devuelve a la zona donde empezó antes
  de eso, no se cuenta nada.
- Espera: después de contar un evento, esa persona no cuenta otro durante
  `espera_s` segundos. Lo que pase en ese tiempo se ignora.
"""
from typing import Optional


class ContadorPorZonas:
    def __init__(self, afuera: str, adentro: str, confirmar_s: float = 0.0, espera_s: float = 0.0):
        if afuera == adentro:
            raise ValueError("La zona de afuera y la de adentro tienen que ser distintas")
        self.afuera = afuera
        self.adentro = adentro
        self.confirmar_s = confirmar_s
        self.espera_s = espera_s
        # Por persona: la primera zona (afuera o adentro) que tocó en el recorrido en proceso
        self._primera: dict[int, str] = {}
        # Por persona: el evento que está por confirmarse y desde cuándo se cumple
        self._por_confirmar: dict[int, tuple[str, float]] = {}
        # Por persona: hasta qué momento no se cuenta nada más
        self._espera_hasta: dict[int, float] = {}

    def en_proceso(self, id_persona: int) -> bool:
        return id_persona in self._primera

    def primera_zona(self, id_persona: int) -> Optional[str]:
        return self._primera.get(id_persona)

    def actualizar(self, id_persona: int, tocando: set[str], ahora: float = 0.0) -> Optional[str]:
        """Recibe las zonas que toca la persona en este cuadro y el momento, en segundos.

        Devuelve "entrada", "salida" o None.
        """
        if ahora < self._espera_hasta.get(id_persona, float("-inf")):
            return None  # acaba de contarse un evento de esta persona: se ignora el resto

        toca_afuera = self.afuera in tocando
        toca_adentro = self.adentro in tocando
        primera = self._primera.get(id_persona)

        if primera is None:
            # Todavía no está en proceso: empieza cuando toca una de las dos (y solo una)
            if toca_afuera and not toca_adentro:
                self._primera[id_persona] = self.afuera
            elif toca_adentro and not toca_afuera:
                self._primera[id_persona] = self.adentro
            return None

        evento = None
        if primera == self.afuera and toca_adentro and not toca_afuera:
            evento = "entrada"
        elif primera == self.adentro and toca_afuera and not toca_adentro:
            evento = "salida"

        if evento is None:
            # Si se devolvió a la zona donde empezó, se cancela lo que estaba por confirmarse.
            # Si está en el medio o en ninguna zona, la confirmación sigue esperando.
            if (primera in tocando) and id_persona in self._por_confirmar:
                del self._por_confirmar[id_persona]
            return None

        pendiente = self._por_confirmar.get(id_persona)
        if pendiente is None or pendiente[0] != evento:
            pendiente = (evento, ahora)
            self._por_confirmar[id_persona] = pendiente
        if ahora - pendiente[1] < self.confirmar_s:
            return None

        # Confirmado
        del self._por_confirmar[id_persona]
        self._primera[id_persona] = self.adentro if evento == "entrada" else self.afuera
        self._espera_hasta[id_persona] = ahora + self.espera_s
        return evento
