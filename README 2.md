# microservicio-poc | Laboratorio de políticas Snyk

**Solo laboratorio.** El POM incluye deliberadamente Log4j 2.14.1 para generar hallazgos. La aplicación no utiliza esa biblioteca. No publicar la imagen, no desplegar ni usar en producción. No se ejecuta el contenedor en Actions.

## Requisitos y configuración

1. Crear dos repositorios privados en GitHub: `microservicio-poc` y `security-policies-poc`, con rama `main`. Extraer cada ZIP en la raíz del repositorio correspondiente, incluyendo archivos ocultos (`.github`, `.snyk`). Subir primero el central.
2. En el repositorio central, ejecutar **Validate central policies** y confirmar el resultado. Las políticas iniciales están vacías. Si se cambia el nombre del microservicio, renombrar `policies/microservicio-poc` en el central para que coincida exactamente.
3. En el repositorio de aplicación, abrir Settings > Secrets and variables > Actions.

| Tipo | Nombre | Valor |
|---|---|---|
| Secret | SNYK_TOKEN | Token de una cuenta de servicio de la organización de laboratorio con acceso SCA y Container |
| Secret | POLICY_REPO_TOKEN | Fine-grained PAT de lectura Contents del repo central privado (o token de instalación de GitHub App generado dinámicamente con un step corporativo). No reutilizar el token de Snyk. |
| Variable | SNYK_ORG | ID de la organización Snyk de pruebas (recomendado) |
| Variable | POLICY_REPO | Opcional: `ORG/security-policies-poc`; si falta, usa el mismo owner del microservicio |
| Variable | POLICY_REF | Opcional: `main` por defecto; para reproducibilidad, usar SHA de un commit central |
| Variable | SNYK_CLI_VERSION | Opcional: versión npm exacta; por defecto `latest`, solo para laboratorio |
| Variable | DOCKER_BASE_IMAGE | Opcional: imagen base accesible, por defecto `eclipse-temurin:17-jre` |

GitHub debe permitir las acciones utilizadas. El token integrado no es suficiente para otro repositorio privado. El workflow se ejecuta manualmente desde Actions > POC - Snyk policy comparison > Run workflow. No se configura ninguna integración real con ROP.

### Adaptación corporativa

El flujo inicial utiliza Maven del runner, Maven Central, una imagen base pública y CLI oficial vía npm. Si la red corporativa los restringe, sustituir el step de instalación Snyk por el del binario certificado y configurar Maven/JFrog (incluyendo OIDC y repositorios autorizados) antes de compilar. Para imagen privada, autenticar Docker antes del build y definir DOCKER_BASE_IMAGE. No se inventan URLs, nombres de repositorios ni configuraciones de OIDC. Fijar acciones por SHA y CLI/base por versión o digest para certificar.

## Pruebas (en este orden)

1. **A - Baseline:** ambas políticas centrales vacías, ejecutar sin inputs. Descargar `snyk-raw` y `consolidation-rop-poc`. Identificar un ID de `vulnerabilities[].id` en `sca-baseline.json` y otro en `container-baseline.json` (si el reporte es array, revisar cada proyecto). Registrar los IDs reales, no asumir que SCA y Container comparten IDs.
2. **B - Local:** mantener vacías las políticas centrales. Repetir con `sca_local_id` y opcionalmente `container_local_id`. El pipeline crea excepciones temporales de 30 días mediante `snyk ignore`; no hace commit. Verificar que SCA baseline conserva el ID, SCA local lo reduce y SCA central con política vacía lo conserva (hipótesis de precedencia). Container compara tres políticas explícitas; su caso local no prueba descubrimiento automático de `.snyk`.
3. **C - Central:** editar solo el archivo del producto correspondiente en el repo central con un ID real, razón y vencimiento futuro (ver su README). Hacer merge y ejecutar sin inputs. Verificar si la política central reduce el ID y baseline SCA lo conserva. Si se fijó POLICY_REF, actualizarlo al commit aprobado.
4. **D - Conflicto:** usar una excepción central para ID A y un input local para ID B del mismo producto. Comprobar si central aplica A pero no B. No dar por hecho que el CLI descarta la política local en SCA; este es el propósito de la prueba.
5. **E - Vencimiento:** poner una fecha pasada en una excepción central, repetir y comprobar si reaparece el hallazgo. El validador central permite expiradas para esta prueba y muestra advertencia.
6. **F - Fallos:** cambiar POLICY_REF por uno inválido o revocar el token de lectura en el laboratorio; la ejecución debe fallar y no generar un resultado autorizable. Restaurar después. Probar también SNYK_TOKEN inválido.

La presencia de otras vulnerabilidades no invalida una prueba: comparar por ID y por número de ocurrencias. Diferencias también pueden deberse a cambios del catálogo Snyk; comparar las tres ejecuciones del mismo run.

## Qué hace el workflow

- Checkout del código y las políticas; compila JAR, construye imagen Docker local (no la publica).
- SCA: `snyk test --ignore-policy`, `snyk test` con política local, `snyk test --policy-path=...` con central.
- Container: política explícita vacía, política explícita local y política explícita central. **No equivale a un baseline universal sin ignores**: `--ignore-policy` no está documentado para Container. Comprobar los ignores de consola y organización por separado.
- Los exit codes 0 y 1 se aceptan como ejecuciones del scanner; otros códigos o falta de reporte invalidan la evidencia. El job de consolidación se ejecuta incluso si el escaneo falla (excepto cancelación). Si no hay artifact, la descarga falla; no hay autorización.
- `comparison.json` enumera IDs ausentes y cambios de ocurrencias; `rop-payload-poc.json` contiene reportes de línea base sin recortar severidades, metadatos y estado `NOT_EVALUATED`. Es un contrato ilustrativo, no el esquema de ROP. **Un workflow verde no equivale a una aprobación.** Si hay errores se marca incompleto y falla la consolidación. No hay jobs de publicación o despliegue.

## Limitaciones

No incluye SAST, SBOM, API ROP, un gate real ni controles de organización. El workflow y la política local se pueden cambiar por quien tenga escritura: es un laboratorio, no una frontera de seguridad. El código del proyecto y la política central comparten runner en el job scan. Para producción, proteger workflows y scripts, aislar credenciales y ejecución de código no confiable, verificar procedencia, proteger repos central y artefactos, y exigir autorización ROP vinculada al artefacto antes de publicar/promover/desplegar. El comparador está diseñado para el JSON Snyk con `vulnerabilities`; si el binario certificado tiene otro formato, falla de forma explícita y debe adaptarse. No subir reportes sensibles fuera del entorno autorizado.

## Documentación
- https://docs.snyk.io/developer-tools/snyk-cli/commands/test
- https://docs.snyk.io/developer-tools/snyk-cli/commands/container-test
- https://docs.snyk.io/developer-tools/snyk-cli/commands/ignore
- https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows
