# Guía de usuario · SmartOps Attendance (checador)

Para Recursos Humanos, gerentes y administradores. El trabajador no entra al panel: solo checa en el
reloj (huella, rostro o tarjeta).

Se entra desde cualquier navegador de la oficina con la dirección que dio el instalador (por
ejemplo `http://192.168.1.20/`). También funciona en el celular, conectado a la red de la empresa.

## Quién puede hacer qué

| Rol | Para quién | Puede |
|---|---|---|
| **ROOT** | Dueño o director | Todo, incluido crear usuarios, dar permisos por pantalla y eliminar en definitiva |
| **ADMIN** | Administrador del sistema | Todo lo de operación: autorizar relojes, servidor de hora, configuración |
| **RRHH** | Recursos Humanos | Corregir checadas (siempre con motivo), acuerdos, jornada y reportes |
| **MANAGER** | Gerente de departamento | Ver solo a la gente de **su** departamento |

ROOT puede ajustar a cada usuario qué pantallas ve (**Configuración → Usuarios y permisos**).

## Panel en vivo (inicio)

Lo primero que ves. Se actualiza solo.

- **Arriba:** asistencias, retardos y faltas de hoy, y la plantilla activa. El sello **"Registro
  íntegro"** confirma que ninguna checada fue alterada.
- **Requiere atención:** quién no ha checado entrada, alertas de jornada (12 horas, días sin descanso,
  olvido de salida), relojes con problemas y checadas que llegaron tarde del reloj. Toca una fila
  para ir a resolverla.
- **Cumplimiento (LFT):** trabajadores sin acuerdo firmado o con acuerdo por actualizar.
- **En turno ahora:** quién está trabajando en este momento y quién salió a comer.
- **Flujo de checadas:** las últimas checadas, con buscador y filtro por departamento.

### Corregir una checada

Las checadas **nunca se borran ni se editan**: la ley pide que el registro sea confiable. Lo que se
hace es dejar una corrección con motivo, que queda en la bitácora.

- **Corregir** (lápiz): cambia la hora o el tipo de una checada. Pide motivo.
- **Anular** (círculo tachado): la checada deja de contar. Pide motivo.
- **Checada olvidada**: agrega una checada que el trabajador no hizo (por ejemplo, olvidó checar su
  salida). Pide motivo.

La checada original se queda visible (tachada) y en **Auditoría** se ve quién corrigió, cuándo y por
qué.

## Directorio

Alta, edición y baja de trabajadores. El **número de empleado debe ser el mismo que tiene en el
reloj**; así se relacionan sus checadas.

**Acuerdo del trabajador:** la ley pide que el trabajador acepte por escrito el registro electrónico
de su jornada y, si se usa huella o rostro, el aviso de privacidad. En **Acuerdo**:
1. El trabajador lee el texto en pantalla.
2. Acepta con **firma en pantalla**, un **PIN** que él mismo teclea, o **acuse** en papel firmado.
3. Se genera una **constancia en PDF** que puedes descargar e imprimir.

Si cambia su horario o el texto del acuerdo, aparece como **"por actualizar"** y hay que volver a
firmarlo.

## Turnos y horarios

Define cada turno: entrada, salida, comida y tolerancia de retardo. Cada trabajador tiene un turno.
Los turnos nocturnos se manejan bien: una jornada que cruza la medianoche cuenta como un solo día.

## Departamentos

Áreas de la empresa, su sucursal o centro de trabajo, su encargado y su correo. Los gerentes
(MANAGER) solo ven a la gente de su departamento.

## Jornada y Ley 40 h

Calcula, semana por semana y por trabajador, con las reglas del año:
- **Horas ordinarias** y **tiempo extra**: el extra dentro del límite (hasta 4 horas al día, 4 días y
  12 horas a la semana) se paga **doble**; lo que pase de esos límites, **triple**. Los minutos sueltos
  (menos de 30 al día, por llegar antes o salir un poco después) no cuentan como extra.
- **Jornada diurna, nocturna o mixta**: 8, 7 o 7.5 horas ordinarias al día, según cuántas horas caen
  entre las 20:00 y las 06:00.
- **Tope semanal** de la reforma: 48 h en 2026 y baja 2 horas por año hasta 40 h en 2030 (la gráfica
  de arriba lo muestra).
- **Domingos trabajados** (prima dominical) y **días seguidos sin descanso** (uno por cada seis).
- **Alertas:** jornadas de más de 12 horas, extra fuera de límite y olvidos de salida.

Usa los filtros de fechas, departamento y centro de trabajo; "Solo semanas con alertas" deja lo que
hay que revisar.

> Los límites salen de la reforma a la LFT (DOF 1-may-2026) y están en un archivo de configuración,
> no en el código. Valídalos con tu abogado laboral y tu contrato colectivo; si cambian, se ajustan
> sin reinstalar.

## Reportes e inspección

- **Vista previa de nómina:** entradas, comidas, salidas y horas trabajadas por jornada, con filtros.
- **Exportar** a **Excel** o **CSV** (abre bien en Excel, con acentos).
- **PDF para inspección de la STPS:** lo genera el sistema con el cálculo de jornada y un **sello**
  que permite comprobar que el documento no fue modificado.

## Auditoría

- **Verificar integridad:** revisa que la cadena de checadas esté completa y sin alteraciones.
- **Bitácora de correcciones:** cada corrección, anulación o alta, con usuario, fecha y motivo.
- **Checadas diferidas:** las que llegaron tarde del reloj (por ejemplo, si estuvo sin red).

## Relojes y hora

- **Lista de relojes** con su estado: en línea, sin conexión, pendiente o dado de baja; y su última
  checada.
- **Autorizar** un reloj nuevo (solo administrador). Hasta entonces sus checadas no se aceptan, pero
  el reloj las guarda y las manda al autorizarlo.
- **Ajustar hora:** pone en el reloj la hora del servidor.
- **Servidor de hora:** prueba y guarda el servidor NTP de la empresa (solo administrador).
- El aviso rojo de arriba ("avisos de relojes y hora") aparece en todas las pantallas cuando un reloj
  o la hora necesitan atención.

## Configuración

- **Cambiar mi contraseña.**
- **Sincronizar hora del reloj checador:** manda la hora del servidor a los relojes.
- **Usuarios y permisos** (solo ROOT): crear usuarios, asignar rol, departamento y pantallas.

## Preguntas frecuentes

**Un trabajador dice que sí checó y no aparece.** Revisa en **Relojes y hora** que su reloj esté en
línea. Si estuvo sin conexión, la checada llega en cuanto vuelve (aparece como diferida). Si de
verdad no checó, usa **Checada olvidada** con el motivo.

**¿Por qué no puedo borrar una checada?** Porque el registro debe servir como prueba ante una
inspección o un juicio. Se anula con motivo y queda la historia completa.

**¿Qué hora cuenta, la del reloj o la del servidor?** La del servidor, que toma la hora oficial. Si un
reloj se desfasa, el sistema lo avisa y se puede ajustar.

**¿Funciona sin internet?** Sí. Todo corre en el servidor de la empresa. Internet solo hace falta si
se quieren mandar reportes por correo.
