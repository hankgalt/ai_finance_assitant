"""Calculate a read-only retention preview for Finance application image packages."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal

PACKAGE_NAMES = ("finance-assistant-backend", "finance-assistant-frontend")
REPOSITORY = "finance-containers"
KEEP_COUNT = 5

Disposition = Literal[
    "protected", "recent", "proposed", "immutable-tags", "deferred", "withheld", "dependency"
]
REMOVAL_ELIGIBLE_DISPOSITIONS: frozenset[Disposition] = frozenset({"proposed", "immutable-tags"})


class RetentionReadbackError(RuntimeError):
    """Report a bounded reason why the operator cannot rely on a preview input."""


@dataclass(frozen=True, slots=True)
class RegistryScope:
    """Identify the exact Finance project, region, and two staging registry packages."""

    project: str
    project_number: str
    region: str

    @property
    def repository(self) -> str:
        """Return the Artifact Registry resource name derived from this scope."""

        return f"projects/{self.project}/locations/{self.region}/repositories/{REPOSITORY}"

    @property
    def root(self) -> str:
        """Return the Docker repository prefix without a package, tag, or digest."""

        return f"{self.region}-docker.pkg.dev/{self.project}/{REPOSITORY}"


@dataclass(frozen=True, slots=True)
class RegistryImage:
    """Validated registry metadata for one digest, including index and referrer links."""

    package: str
    digest: str
    uploaded_at: datetime
    tags: tuple[str, ...] = ()
    children: tuple[str, ...] = ()
    deployable: bool = True
    subject: str | None = None


@dataclass(frozen=True, order=True, slots=True)
class Protection:
    """A verified reason to retain one package digest."""

    package: str
    digest: str
    reason: str


@dataclass(frozen=True, slots=True)
class ImageDecision:
    """One observed image with its review disposition and any protection reasons."""

    image: RegistryImage
    disposition: Disposition
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PackagePreview:
    """Retention results for a package and any reason proposals were withheld."""

    package: str
    versions: int | None
    overflow: int | None
    rows: tuple[ImageDecision, ...]
    blockers: tuple[str, ...]


def oldest_removal_candidates(packages: Iterable[PackagePreview]) -> list[RegistryImage]:
    """Return eligible images across packages, oldest first with stable package and digest ties."""

    return sorted(
        (
            row.image
            for package in packages
            for row in package.rows
            if row.disposition in REMOVAL_ELIGIBLE_DISPOSITIONS
        ),
        key=lambda image: (image.uploaded_at, image.package, image.digest),
    )


def cap_removal_candidates(
    packages: tuple[PackagePreview, ...], max_removals: int
) -> tuple[PackagePreview, ...]:
    """Keep each package's oldest eligible digests up to its limit and defer its excess.

    Preserve row order and all protection decisions. Zero defers every eligible digest, and a
    negative limit raises ValueError. Return the original previews when nothing is deferred.
    """

    if max_removals < 0:
        raise ValueError("MAX_REMOVALS must be a nonnegative integer")
    deferred = {
        (image.package, image.digest)
        for package in packages
        for image in oldest_removal_candidates((package,))[max_removals:]
    }
    if not deferred:
        return packages
    return tuple(
        replace(
            package,
            rows=tuple(
                replace(row, disposition="deferred")
                if (row.image.package, row.image.digest) in deferred
                else row
                for row in package.rows
            ),
        )
        for package in packages
    )


def _dependencies(images: dict[str, RegistryImage]) -> tuple[dict[str, set[str]], set[str]]:
    """Resolve index children and referrers, rejecting missing or cyclic index relationships."""

    children = {digest: set(image.children) for digest, image in images.items()}
    parents = {part for references in children.values() for part in references}
    pending = children.copy()
    while pending:
        leaves = {digest for digest, refs in pending.items() if not refs}
        if not leaves:
            raise RetentionReadbackError("manifest relationships are missing or cyclic")
        pending = {
            digest: refs - leaves for digest, refs in pending.items() if digest not in leaves
        }

    for image in images.values():
        if not image.deployable and image.subject is None and image.digest not in parents:
            raise RetentionReadbackError("registry provenance relationship is unresolved")
        if image.subject is not None:
            if image.subject not in images or image.subject == image.digest:
                raise RetentionReadbackError("image referrer subject is missing or invalid")
            children[image.subject].add(image.digest)
    return children, parents


def _closure(digests: Iterable[str], dependencies: dict[str, set[str]]) -> set[str]:
    """Return all selected digests and their transitive local manifest dependencies."""

    found: set[str] = set()
    pending = set(digests)
    while pending:
        digest = pending.pop()
        if digest not in found:
            found.add(digest)
            pending.update(dependencies[digest] - found)
    return found


def _disposition(
    image: RegistryImage,
    *,
    protected: dict[str, set[str]],
    recent: set[str],
    roots: set[str],
    blocked: bool,
    immutable_tags: bool,
) -> Disposition:
    """Assign the review disposition without offering a dependent manifest for removal."""

    if image.digest in protected:
        return "protected"
    if image.digest in recent:
        return "recent"
    if image.digest not in roots:
        return "dependency"
    if blocked:
        return "withheld"
    if immutable_tags and image.tags:
        return "immutable-tags"
    return "proposed"


def plan_package(
    package: str,
    images: Iterable[RegistryImage],
    protection: Iterable[Protection],
    *,
    immutable_tags: bool,
    blockers: tuple[str, ...] = (),
) -> PackagePreview:
    """Keep protected builds first, fill to five by upload time, and suppress unsafe proposals.

    Inputs are normalized readback facts for one package. Multiple tags on one digest count
    once. An index and its dependent manifests count as one deployable build. Referrers and
    children never become independent proposals.
    This calculation performs no I/O and treats an incomplete graph as a blocked preview.
    """

    ordered = sorted(
        sorted(images, key=lambda image: image.digest),
        key=lambda image: image.uploaded_at,
        reverse=True,
    )
    by_digest = {image.digest: image for image in ordered}
    try:
        if len(by_digest) != len(ordered) or any(image.package != package for image in ordered):
            raise RetentionReadbackError("registry digest or package binding is ambiguous")
        dependencies, children = _dependencies(by_digest)
        protected: dict[str, set[str]] = defaultdict(set)
        for item in protection:
            if item.package != package or item.digest not in by_digest:
                raise RetentionReadbackError("protected image is absent from registry readback")
            protected[item.digest].add(item.reason)
    except RetentionReadbackError as error:
        return PackagePreview(
            package,
            None,
            None,
            tuple(ImageDecision(image, "withheld") for image in ordered),
            (*blockers, str(error)),
        )

    roots = {
        image.digest
        for image in ordered
        if image.deployable and image.subject is None and image.digest not in children
    }
    # A retained runtime may reference the child digest of an older tagged index.
    for root in roots - protected.keys():
        if (_closure((root,), dependencies) - roots) & protected.keys():
            protected[root].add("references a protected manifest")
    retained_roots = roots & protected.keys()
    unprotected = [image.digest for image in ordered if image.digest in roots - retained_roots]
    recent = set(unprotected[: max(KEEP_COUNT - len(retained_roots), 0)])
    for dependency in _closure(protected, dependencies) - protected.keys():
        protected[dependency].add("dependency of a protected image")
    for dependency in _closure(recent, dependencies) - recent - protected.keys():
        protected[dependency].add("dependency of a recent image")

    rows = tuple(
        ImageDecision(
            image,
            _disposition(
                image,
                protected=protected,
                recent=recent,
                roots=roots,
                blocked=bool(blockers),
                immutable_tags=immutable_tags,
            ),
            tuple(sorted(protected.get(image.digest, ()))),
        )
        for image in ordered
    )
    return PackagePreview(
        package, len(roots), max(len(retained_roots) - KEEP_COUNT, 0), rows, blockers
    )
