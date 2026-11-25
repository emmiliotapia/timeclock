# Checadores disponibles con CT Internacional (mayorista)

Fuente: ctonline.mx, búsqueda "checador", consultada el **25-nov-2026** con la cuenta de distribuidor.
29 resultados (24 equipos + 5 accesorios). Precios **de distribuidor** tal como los muestra la cuenta
(tipo de cambio del sitio: USD 1 = 19.74 MXN). Falta confirmar si incluyen IVA y el stock por sucursal
(Mexicali). Los precios y existencias cambian: revisa antes de cotizar.

## Qué funciona con nuestro checador

Nuestro sistema recibe checadas de relojes **ZKTeco** de dos formas:
- **ADMS / Push**: el reloj manda cada checada al servidor en cuanto ocurre. Es la mejor opción.
- **Conector por red (TCP/IP)**: el servidor se conecta al reloj y descarga las checadas.

Hikvision, Dahua y Anviz usan protocolos propios. **Hoy no funcionan** con el sistema; habría que
escribir un conector para cada marca. Un reloj que solo descarga por USB no sirve para un registro
en línea.

> La columna "¿Funciona?" es una evaluación por modelo y marca. Antes de vender un modelo,
> confirma en su ficha que diga **ADMS** o **Push** y **TCP/IP**, y pruébalo una vez con el demo.

## Recomendados (ZKTeco)

| Modelo | Qué es | Existencia | Precio MXN | ¿Funciona? |
|---|---|---|---|---|
| **ZKTeco UA860ID** | Huella + tarjeta 125 kHz, 3,000 usuarios, 50,000 eventos, TCP/IP y WiFi | **3** | $3,008.57 | Sí (ADMS/red). **Mejor opción disponible hoy** |
| **ZKTeco K30** | Huella, 500 usuarios, acceso y asistencia | **30** | $1,719.55 | Sí por red; confirmar ADMS en el firmware. El económico con existencia |
| ZKTeco K40 | Huella BioID 1,000, TCP/IP | Sobre pedido | $1,613.94 | Sí por red; confirmar ADMS |
| ZKTeco MB10-VL | Huella (500) + rostro (100), luz visible | Sobre pedido | $1,860.69 | Sí (ADMS). Facial económico |
| ZKTeco F22ID | Huella + tarjeta, 3,000 usuarios (más de acceso que de asistencia) | Sobre pedido | $2,887.96 | Sí (ADMS/red) |
| ZKTeco P160 | Multibiométrico (rostro, palma, huella) | Sobre pedido | $2,608.84 | Sí (ADMS) |
| ZKTeco TF1700 | Acceso y asistencia, huella | Sobre pedido | $4,321.48 | Sí por red; confirmar ADMS |
| ZKTeco G3 PRO ID | Rostro + huella + tarjeta, gama alta | Sobre pedido | $6,877.81 | Sí (ADMS) |
| ZKTeco LX50 | Huella BioID 5,000, contraseñas | Sobre pedido | $852.37 | **No en línea**: solo descarga por USB |

## Otras marcas (hoy no compatibles)

| Modelo | Qué es | Existencia | Precio MXN |
|---|---|---|---|
| Hikvision DS-K1T320MFWX-B/S (Min Moe) | Rostro + huella + tarjeta Mifare, WiFi, batería, app/nube | **500** | $1,603.09 |
| Hikvision DS-K1T344EBFWX-E1 (Min Moe) | Rostro (3,000) + huella + tarjeta EM | **200** | $3,272.10 |
| Hikvision DS-K1A8503EF-B | Huella, tarjeta, contraseña, 1,000 usuarios | **200** | $944.16 |
| Hikvision DS-K1T341AMF | Rostro sin contacto, 1,500, Mifare | Sobre pedido | $3,903.98 |
| Hikvision DS-K1T671-M | Rostro sin contacto, 5,000 rostros, Mifare | Sobre pedido | $6,831.82 |
| Dahua DH-ASA2212GL | 3,000 usuarios/tarjetas/huellas, 100,000 registros | Sobre pedido | $851.19 |
| Dahua DHI-ASA1222GL | Asistencia con huella | Sobre pedido | $838.95 |
| Dahua ASA1222G | 1,000 usuarios, Mifare, 2,000 huellas, batería | Sobre pedido | $1,608.42 |
| Dahua ASA1222GL-D | 1,000 usuarios, batería | Sobre pedido | $1,021.94 |
| Dahua DHI-ASA1222E-S | Asistencia con huella | Sobre pedido | $960.55 |
| Dahua DHI-ASA1222E | Asistencia con huella | Sobre pedido | $799.27 |
| Dahua ASA3223A-W | Rostro, pantalla táctil 4.3", WiFi, 2,000 rostros | Sobre pedido | $1,571.50 |
| Anviz AN-GC100 (promoción) | Huella, pantalla 2.8" | Sobre pedido | $1,285.27 (antes $1,345.87) |
| Anviz AN-W1PRO | Asistencia con huella | Sobre pedido | $2,067.17 |
| Anviz AN-C2PRO | Biométrico | Sobre pedido | $5,755.39 |
| Nextep NE-234 | Rostro + huella | Sobre pedido | $1,257.61 |
| Nextep NE-230 | Huella | Sobre pedido | $634.09 |

Nextep: no está claro qué protocolo usa (algunos relojes genéricos son ZKTeco con otra marca). Si
interesa por precio, hay que probar uno antes de ofrecerlo.

## Accesorios

| Producto | Para qué | Existencia | Precio MXN |
|---|---|---|---|
| Dahua ID-EM | Tarjeta de proximidad 125 kHz (tipo EM) | Sobre pedido | $5.13 |
| Dahua ID-SM | Llavero de proximidad 125 kHz (tipo EM) | Sobre pedido | $6.51 |
| Dahua DHI-ASM101A | Enrolador USB (huella, tarjeta ID y Mifare) para equipos Dahua | Sobre pedido | $1,219.73 |

Las tarjetas y llaveros EM de 125 kHz deberían leerse en los ZKTeco con "ID" en el nombre (UA860ID,
F22ID), porque son del mismo tipo. Confirmar con una pieza antes de comprar en volumen.

## Lo que sugiero

1. **Para el primer cliente:** ZKTeco **UA860ID**, que sí tiene existencia (3), red y WiFi, tarjeta y
   capacidad de sobra. Como opción económica, el **K30** (30 en existencia), después de confirmar que
   manda las checadas por ADMS.
2. **Comprar uno de cada modelo para pruebas** (UA860ID y K30) y conectarlos al demo antes de ofrecerlos.
3. **Pendiente de producto:** CT tiene mucha existencia de **Hikvision** (Min Moe con rostro, huella,
   WiFi y batería a $1,603). Un conector para Hikvision ampliaría bastante los equipos que podemos
   ofrecer. Vale la pena considerarlo si los clientes los piden.
