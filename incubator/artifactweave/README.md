# ArtifactWeave

- Status: charter
- Planned repository: svend4/artifactweave — not created yet
- Extraction wave: 2

## Назначение и граница

ArtifactWeave собирает керамику, скульптуры, кости и технические артефакты из
3D-фрагментов, сохраняя конкурирующие варианты. Он не смешивается с
HeritageWeave: здесь источник истины — измеренная поверхность и контекст
находки, а не плоский документ.

## Доменная модель

- ScanArtifact: point cloud/mesh, scale, coordinate frame, calibration и hash.
- PhysicalFragment: неизменяемая исходная геометрия и material observations.
- FracturePatch: 3D-поверхность, normals, curvature, thickness и uncertainty.
- JoinHypothesis: SE(3) transform, contact region и независимые evidence scores.
- AssemblyBranch: глобально совместимый набор стыков.
- ContextObservation: слой, место, датировка и экспертное заключение.

## Решения о коде

- **Reuse:** stable IDs, provenance, canonical hashing, alternatives, replay и
  solver contracts из GeoWeave.
- **Adapt:** compatibility graph, top-k, greedy/beam baseline и независимые
  каналы score из meta2; local 3D rendering pattern из infon.
- **Rewrite:** 3D surface descriptors, SE(3) registration, ICP, collision,
  material/stratigraphy validators и mesh export.
- **Do not reuse:** 2D BoundarySignature, virtual curve placement или
  axis-aligned overlap QA.

## Инновационное ядро

Counterfactual physical fit проверяет не только близость двух поверхностей, но и
возможность всей сборки: penetration volume, площадь контакта, согласованность
нормалей, толщины, материала и археологического контекста. Система показывает
минимальное физическое или контекстное противоречие каждой проигравшей версии.

## Первый вертикальный MVP

1. Набор из 10–30 открытых 3D-сканов керамических фрагментов.
2. Импорт PLY/OBJ/glTF с единицами, calibration и content hashes.
3. Поиск fracture patches, локальные descriptors и mutual top-k.
4. Pairwise ICP/RANSAC, beam assembly и три лучшие ветви.
5. Collision/contact verification и экспертное принятие стыка.
6. 3D viewer, alternatives, confidence, glTF и EvidenceBundle export.

## Метрики и отделение

Измеряются correct-join F1, Chamfer/Hausdorff, normal consistency, contact area,
penetration volume и pose error. Нужны два датасета с известной сборкой,
проверенная метрическая шкала, экспертный протокол и независимый benchmark;
визуально красивый fit сам по себе не является доказательством.

## Навигация

[Каталог инкубатора](../README.md) ·
[Архитектура портфеля](../../docs/PROJECT_PORTFOLIO.md)
