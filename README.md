# Asistente de Voz local (Jarvis)

Software en segundo plano para Windows que escucha comandos de voz en español **100% en local**, abre y cierra aplicaciones, carpetas o pestañas del navegador y responde con voz y un sonido de confirmación.

## Cómo usarlo

Haz doble clic en **`AsistenteVoz.exe`** (el código fuente de la bandeja está en `src\AsistenteVoz.cs`).

- No abre ventanas negras de terminal: aparece un **ícono de micrófono azul** en la bandeja del sistema (junto al reloj de Windows).
- Haz clic izquierdo o derecho sobre ese ícono para:
  - **Pausar o reanudar escucha**
  - **Probar voz** o silenciar respuestas habladas
  - **Editar comandos (`atajos.json`)** (se recargan automáticamente al guardar)
  - **Iniciar con Windows** (activar o desactivar el arranque automático al encender el PC)
  - **Salir**

## Comandos incluidos

Activa al asistente anteponiendo `"jarvis"` a tu orden (por ejemplo, `"jarvis abre opera"`, `"jarvis abre whatsapp dentro de opera gx"`, `"jarvis cierra la pestaña de github"` o `"jarvis busca anime en brave"`):

- **Aplicaciones y carpetas:** `"jarvis abre opera"`, `"jarvis abre visual studio code"`, `"jarvis entra la carpeta juegos"`, `"jarvis cierra el opera"`
- **Barra lateral de Opera GX y chats:** `"jarvis abre whatsapp"`, `"jarvis abre discord"`, `"jarvis abre instagram"`, `"jarvis dile hola a vale lucky en whatsapp"`, `"jarvis manda hola en whatsapp"`
- **Pestañas y búsqueda web:** `"jarvis cierra la pestaña de github"`, `"jarvis cierra las últimas dos pestañas"`, `"jarvis busca python en chrome"`
- **Sistema y volumen:** `"jarvis sube el volumen"`, `"jarvis volumen a cincuenta"`, `"jarvis suspende"`

## Cómo agregar más comandos

Edita `atajos.json` desde el menú del ícono en la bandeja (o con el Bloc de notas) y guarda el archivo:

```json
{
  "nombre_asistente": "jarvis",
  "requerir_palabra_activacion": true,
  "voz_respuesta": true,
  "sonido_confirmacion": true,
  "cooldown_segundos": 3,
  "atajos": {
    "opera": "C:\\Users\\danie\\AppData\\Local\\Programs\\Opera GX\\opera.exe",
    "calculadora": "calc.exe"
  }
}
```

## Respaldo inteligente opcional con Qwen (gratis en la nube)

Los comandos locales siguen ejecutándose sin internet en `0 ms`. Opcionalmente puedes activar **Qwen** como respaldo para peticiones en lenguaje natural (sin usar RAM ni GPU local):

1. Obtén una API key gratuita en **Groq** (`https://console.groq.com/keys`, empieza por `gsk_`) o **OpenRouter** (`https://openrouter.ai/keys`, empieza por `sk-or-`).
2. Pégala dentro de `qwen_key.txt` (en la misma carpeta del proyecto; está excluido en `.gitignore` para no subirse nunca a GitHub).
3. Jarvis detecta automáticamente el proveedor según el prefijo de la clave (`proveedor: "auto"` en `atajos.json`). Si no hay clave o falla la conexión, continúa funcionando en modo 100% local.
