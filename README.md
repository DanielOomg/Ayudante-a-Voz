# Asistente de Voz local (sin IA)

Software ultraligero en segundo plano para Windows que escucha comandos de voz en español **100% en local, sin internet y sin IA**, abre aplicaciones y responde con voz y un sonido de confirmación.

## Cómo usarlo

Haz doble clic en **`AsistenteVoz.exe`** (o en `iniciar.bat`).

- No abre ventanas negras de terminal: aparece un **ícono de micrófono azul** en la bandeja del sistema (junto al reloj de Windows).
- Haz clic izquierdo o derecho sobre ese ícono para:
  - **Pausar o reanudar escucha**
  - **Probar voz** o silenciar respuestas habladas
  - **Editar comandos (`atajos.json`)** (se recargan automáticamente al guardar)
  - **Iniciar con Windows** (activar o desactivar el arranque automático al encender el PC)
  - **Salir**

## Comandos incluidos

Puedes decir directamente la frase o anteponer `"asistente"` (por ejemplo, `"abre opera"` o `"asistente abre opera"`), o saludarlo con `"oye asistente"`:

- `"abre opera"` / `"abre opera gx"`
- `"abre visual studio code"` / `"abre code"`
- `"abre calculadora"`
- `"abre bloc de notas"`
- `"abre explorador"`

## Cómo agregar más comandos

Edita `atajos.json` desde el menú del ícono en la bandeja (o con el Bloc de notas) y guarda el archivo:

```json
{
  "nombre_asistente": "asistente",
  "requerir_palabra_activacion": false,
  "voz_respuesta": true,
  "sonido_confirmacion": true,
  "cooldown_segundos": 3,
  "atajos": {
    "abre opera": "C:\\Users\\danie\\AppData\\Local\\Programs\\Opera GX\\opera.exe",
    "abre calculadora": "calc.exe"
  }
}
```
