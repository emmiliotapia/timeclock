# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **RH / nómina (principal):** usa el panel a diario. Revisa quién checó, corrige olvidos con motivo, revisa la jornada de la semana y saca los reportes para nómina y para la STPS.
- **Gerente o dueño:** entra de vez en cuando para ver de un vistazo quién llegó, retardos, horas extra y riesgos legales (semanas fuera de límite, trabajadores sin acuerdo, relojes caídos).
- **Inspector de la STPS o abogado:** no usa el panel; recibe las exportaciones (PDF, CSV, Excel) y la constancia de integridad durante una inspección o un juicio. Lo que se exporta tiene que poder leerse y defenderse.
- **Trabajador:** solo toca el reloj biométrico (o el kiosco en el demo); no entra al panel.

## Product Purpose

Registro electrónico de jornada para empresas mexicanas, pensado para cumplir la reforma de la LFT de 2026 (art. 132 fr. XXXIV, jornada de 48 a 40 h entre 2026 y 2030) y para que el registro valga como prueba: checadas que no se pueden modificar, correcciones con bitácora, acuerdo firmado del trabajador y hora del servidor verificada contra NTP. El éxito es que RH cierre la nómina sin pleitos y que, ante una inspección, la empresa entregue en minutos un reporte que se sostiene.

## Positioning

No es solo un checador: es evidencia laboral. Cadena SHA-256 por checada, triggers que impiden editar o borrar, correcciones como registros nuevos con motivo y autor, motor de reglas por año 2026–2030 y exportación pensada para la STPS. Se instala en el servidor del propio cliente, con su NTP y sus relojes ZKTeco, en lugar de vivir en la nube de un tercero.

## Operating Context

- Se instala en sitio: servidor del cliente en su red, relojes biométricos ZKTeco por ADMS o por bridge local, hora por NTP. El panel se usa en la computadora de RH, en horario de oficina, y a veces desde el celular del gerente.
- Hay un demo público (datos ficticios "Hotel Alameda") con kiosco web para simular checadas; el kiosco es solo para vender.
- Clientes objetivo: hotelería y casinos (turnos 24/7, nocturnos), restaurantes y comercio, industria y talleres, oficinas y servicios.

## Capabilities and Constraints

- Pantallas: Panel en vivo, Directorio (con acuerdo del trabajador), Turnos, Departamentos, Jornada y Ley 40 h, Reportes e inspección STPS, Auditoría (cadena de integridad y bitácora de correcciones), Relojes y hora, Configuración, Login, Kiosco.
- Stack existente: React + Vite + Tailwind, FastAPI + PostgreSQL, Docker.
- Debe funcionar sin internet en el sitio del cliente (sin fuentes ni recursos de CDN externos).
- Roles: ROOT, ADMIN, RRHH y usuarios con módulos permitidos.
- Textos legales marcados como "base para revisión legal"; no afirmar validación legal que no existe.

## Brand Commitments

- El panel lleva la marca de cada cliente (nombre y logo configurables con `EMPRESA_NOMBRE` y logo); SmartOps aparece solo como "hecho por". El diseño debe verse bien con cualquier logo del cliente.
- Idioma: español de México, trato directo y claro.

## Evidence on Hand

- Datos de demo ficticios (Hotel Alameda, 30 empleados, 4 semanas). No hay clientes, testimonios ni certificaciones reales que mostrar; no inventarlos.

## Product Principles

1. La evidencia primero: todo lo que se ve o se exporta debe poder defenderse ante la STPS.
2. Lo urgente se ve sin buscarlo: faltas, semanas fuera de ley, relojes caídos, hora desfasada.
3. Nada se borra: las correcciones se muestran como historia, no como sobrescritura.
4. Neutral ante la marca del cliente: el producto se adapta a su logo, no al revés.
5. Funciona en sitio, sin depender de internet.
