---
name: fuentes
description: Guía para añadir o modificar proveedores de datos de WorldMarketAI, sus descargas, lectura, caché, último dato guardado y cálculos con precios. Úsala antes de cambiar ese código.
user-invocable: false
---

Completa `AGENTS.md` y `docs/decisiones.md`; no los sustituye.

1. Sigue el dato completo antes de cambiarlo: proveedor, descarga, lectura, validación, guardado, cálculo y tarjeta. Reutiliza lo que ya exista.
2. Toda descarga lleva tiempo máximo, límite de tamaño, redirecciones controladas y estado HTTP comprobado. El modelo es `services/descarga_segura.py`.
3. Una respuesta correcta no demuestra que el dato sea válido o actual. Distingue caída, límite de peticiones, respuesta vacía, parcial o con formato cambiado.
4. Toda consulta pasa por `database/respuestas.con_respaldo`, que espera entre intentos y conserva la última respuesta buena. Antes de añadir una, lee las condiciones de la fuente y cuenta las consultas: EODHD da 20 al día.
5. La caché y el último dato guardado conservan fuente, fecha del dato y fecha de consulta. Recuperarlos no los hace actuales.
6. Cada variación define fecha inicial, fecha final y divisa. Un cambio de divisa usa el mismo plazo e indica su fuente.
7. No registres claves, cabeceras sensibles ni datos personales.
8. Imita al proveedor en `tests/proveedores.py` con su formato real. Prueba caída, respuesta vacía, formato cambiado, dato antiguo, divisa distinta y recuperación del último dato guardado.
