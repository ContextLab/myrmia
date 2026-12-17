"""Scoped property paths over checked, explicit documentary identifiers.

The posting list affects discovery only. Each closed step checks every
alternative in the frozen scope, then issues a receipt for its successor.
"""

from dataclasses import dataclass, replace
from itertools import chain, combinations, product
from collections import defaultdict, deque
import json
from . import adjudication as adj
from . import occurrences as occ
from .delivery import canonical, digest
from .native import require


@dataclass(frozen=True)
class Path:
    value: str
    units: tuple = ()
    checks: tuple = ()
    evidence: tuple = ()
    projection: str = ""
    connectors: tuple = ()
    resumed: frozenset = frozenset()

    def extend(self, value, row, seq):
        return Path(
            value,
            self.units + (row["unit"],),
            self.checks + (seq,),
            self.evidence + (row["id"],),
            resumed=self.resumed,
        )


def unique(items):
    return list(dict.fromkeys(items))


def display(term):
    m = occ.REF.fullmatch(term)
    return m[2] if m else term


def symbol(term):
    # A documentary identifier is not an instruction or a model reply.
    return digest(canonical(["typed value", term]))


def pronoun(term):
    return term.casefold() in {"she", "he", "they", "it"}


def disjoint(endpoint, objects, kind):
    if kind == "length":
        normalized = occ.measure(endpoint)
        return normalized is not None and normalized not in objects
    return occ.REF.fullmatch(endpoint) and not any(same(endpoint, t) for t in objects)


def same(endpoint, term):
    ref = occ.REF.fullmatch(endpoint)
    return endpoint == term or (
        ref and ref[1] in ("unknown", "she", "he", "they", "it") and ref[2] == display(term)
    )


def possible_fork(root, edges, terminals):
    """Can two terminal names coexist under one choice of optional arcs?

    To keep both names terminal, omit their outgoing edges. All remaining
    edges may be used together, so one connectivity check suffices per pair.
    """
    incoming = defaultdict(set)
    for start, targets in edges.items():
        for end in targets:
            incoming[end].add(start)
    for pair in combinations(sorted(terminals), 2):
        sinks = set(pair)
        reached = set()
        queue = [root]
        while queue:
            key = queue.pop()
            if key in reached:
                continue
            reached.add(key)
            if sinks <= reached:
                return True
            queue.extend(incoming[key] - sinks - reached)
            if key not in sinks:
                queue.extend(edges[key] - reached)
    return False


def assignments(required, optional, slots, universe, permit=lambda: None):
    slots = tuple(slots)
    arity = sum(term is None for pair in slots for term in pair)
    names = sorted(universe)
    for idx, choice in enumerate(product(names, repeat=arity)):
        if not idx % 128:
            permit()
        values = iter(choice)
        forward = defaultdict(set)
        edges = defaultdict(set)
        for a, b in chain(required, optional, slots):
            a = a or next(values)
            b = b or next(values)
            if a == b and (a, b) not in required:
                continue
            forward[a].add(b)
            edges[a].add(b)
            edges[b].add(a)
        yield forward, edges


def connected(edges, root):
    seen = {root}
    queue = [root]
    while queue:
        term = queue.pop()
        for other in edges[term] - seen:
            seen.add(other)
            queue.append(other)
    return seen


def alias_options(root, required, optional, slots, universe, permit=lambda: None):
    """Possible component and ambiguity over simultaneous assignments.

    Each None is an independent mention, including repeated pronouns.
    Keep one assignment in memory. A path or fork must exist entirely
    inside a single assignment, never across the union of alternatives.
    """
    reachable = set()
    fork = False
    for forward, edges in assignments(required, optional, slots, universe, permit):
        seen = connected(edges, root)
        reachable.update(seen)
        if not fork and any(len(forward[k]) > 1 for k in seen):
            fork = possible_fork(root, forward, seen - {a for a, b in required})
        if fork and reachable == universe:
            break
    return frozenset(reachable), fork


# Scope-wide objections and ambiguous singular terms prevent a definitive
# conflict decision. A separate uncertain record may block publication,
# but cannot refute a contradiction on two independently checked originals.
# Select the diagnostic by meaning, never by document arrival order.
PRIORITY = (
    "unverified_objection",
    "incomplete",
    "unsupported_predicate",
    "ambiguous",
    "disputed",
    "unverified_binding",
    "unresolved_identity",
    "unresolved_type",
    "type",
    "quantity",
    "unresolved_scope",
    "cycle",
    "missing_dependency",
)


class Search:
    def __init__(self, flow, scope):
        self.flow, self.db = flow, flow.db
        self.conditions = scope
        self.scope = "/".join(scope)
        self.version = digest(
            canonical([flow.cfg["id"], flow.cfg["submission"], flow.cfg["schema"], scope])
        )
        self.target = "[" + self.scope + "] "
        self.problem = None
        self.hard = None
        self.disputes = []
        self.conflicts = []
        self.by_field = defaultdict(list)
        self.trails = {}
        self.trail_checks = {}
        self.subjects = {}
        self.deferred = defaultdict(list)
        self.unmatched = []
        self.properties = {}
        self.singularities = []
        self.directed = []
        self.exclusion_checks = set()
        self.missing = []
        self.assessments = {}
        self.withdrawn = set()
        self.alias_cache = {}
        self.loop = {}
        self.possible_names = {}
        self.components = defaultdict(lambda: defaultdict(list))
        self.projected = {}
        self.visited = defaultdict(set)
        self.forks = set()
        self.wildcards = defaultdict(dict)
        self.alias_receipts = set()
        self.excluded = defaultdict(list)
        self.excluded_links = {}
        self.unclear_types = set()
        self.equivalent = {}
        self.links = defaultdict(list)

    def issue(self, kind, subject, ids, checks, state):
        return self.flow.issue(kind, subject, [self.version, *ids], list(checks), state)

    def block(self, reason, task, path, open_question=True):
        issue = self.issue("required", task, path.evidence, path.checks, "blocked")
        diagnostic = dict(
            code=reason,
            question=1,
            dependency=issue,
            spans=unique(path.units),
            checks=unique(path.checks),
        )
        if reason == "missing_dependency":
            # A sibling can supply the answer, but cannot keep this
            # alternative closed after its prerequisite was withdrawn.
            self.missing.append(diagnostic)
        if reason == "disputed":
            self.disputes.append(diagnostic)
        elif open_question and (
            not self.hard or PRIORITY.index(reason) < PRIORITY.index(self.hard["code"])
        ):
            self.hard = diagnostic
        if not self.problem or self.problem["code"] == "missing_dependency":
            self.problem = diagnostic

    def revalidate(self, checks):
        # An equal spelling can collapse writer choices, never the
        # premises consumed to evaluate those choices and their rivals.
        consumed = {
            seq
            for records in self.by_field.values()
            for proof, _ in records
            for seq in proof.checks
        }
        prefixes = {seq for branch in self.missing for seq in branch["checks"]}
        exclusions = {
            seq for proofs in self.exclusion_checks for seq in self.preferred(proofs).checks
        }
        stale = [
            seq
            for seq in sorted(set(checks) | consumed | self.alias_receipts | prefixes | exclusions)
            if self.assessments.get(seq) in self.withdrawn
        ]
        if stale:
            affected = [
                branch["dependency"]
                for branch in self.missing
                if not set(stale).isdisjoint(branch["checks"])
            ]
            issue = self.issue("reopened", "withdrawn premise", affected, stale, "unverified")
            return dict(code="unverified_binding", question=1, dependency=issue, checks=stale)
        return None

    def withdrawn_proof(self, path):
        return any(self.assessments.get(seq) in self.withdrawn for seq in path.checks)

    def preferred(self, proofs):
        return min(proofs, key=self.withdrawn_proof)

    def components_of(self, subjects):
        return {self.equivalent.get(s, s) for s in subjects}

    def bridge(self, left, right):
        """Return actual consumed alias proofs, never a component label.

        Prefer a live route. If all routes have been withdrawn, return
        the stale chain so the normal revalidation records its reopening.
        """
        if not left.isdisjoint(right):
            return ()
        for live_only in (True, False):
            seen = set(left)
            queue = deque((s, ()) for s in sorted(left))
            while queue:
                name, route = queue.popleft()
                for other, proof in self.links[name]:
                    if other in seen or (live_only and self.withdrawn_proof(proof)):
                        continue
                    if other in right:
                        return (*route, proof)
                    seen.add(other)
                    queue.append((other, (*route, proof)))
        raise ValueError("No checked alias path for claimed identity")

    def resolve_objections(self):
        """Revalidate conflict witnesses after every assessment is known."""
        # Choose a separating witness only after all turns that could
        # withdraw a declaration. Polarity pairs need no separation.
        for task, subject, kind, first, second, opposite in self.conflicts:
            premises = [first, second]
            premises.extend(self.bridge(self.subjects[first], self.subjects[second]))
            if opposite:
                premises.extend(self.bridge({first.value}, {second.value}))
            else:
                premises.extend(self.distinct_proofs(kind, first.value, second.value))
            blocked = Path(
                subject,
                tuple(u for p in premises for u in p.units),
                tuple(c for p in premises for c in p.checks),
                tuple(e for p in premises for e in p.evidence),
            )
            self.block("disputed", task, blocked)
        live = []
        for dispute in self.disputes:
            stale = [
                seq for seq in dispute["checks"] if self.assessments.get(seq) in self.withdrawn
            ]
            if stale:
                self.issue(
                    "reopened", "withdrawn binding", [dispute["dependency"]], stale, "unverified"
                )
            else:
                live.append(dispute)
        if live and (
            not self.hard or PRIORITY.index("disputed") < PRIORITY.index(self.hard["code"])
        ):
            return min(live, key=lambda d: (len(d["spans"]), len(d["checks"])))
        if self.disputes and not live and not self.hard:
            return dict(code="unverified_binding", question=1)
        return self.hard

    def rows(self, predicate):
        return self.db.execute(
            """SELECT * FROM ev_candidates WHERE producer='original-v1'
            AND scope=? AND predicate=? ORDER BY id""",
            (self.scope, predicate),
        )

    def admit(self, path, row, value, identities=(), *, alternative=False):
        # Reopen the exact byte interval and rebuild the candidate. An index
        # match or a type-compatible name alone never decides identity.
        d = json.loads(row["details"])
        unit = self.db.execute("SELECT * FROM ev_units WHERE id=?", (row["unit"],)).fetchone()
        raw = self.flow.original(row["unit"]).encode()
        start, end = d["start"] - unit["start"], d["end"] - unit["start"]
        require(0 <= start < end <= len(raw), "Invalid binding interval")
        original = raw[start:end].decode()
        require(
            occ.parts(original)
            == tuple(
                row[k] for k in ("subject", "predicate", "object", "scope", "polarity", "state")
            )
            and row["scope"] == self.scope,
            "Stale binding",
        )
        prior = path.connectors or path.checks[-1:]
        note = "Statement: " + original
        if prior:
            note += "\nChecked connector: " + path.value + " in " + self.scope
        for side, identity in identities:
            note += "\nChecked " + side + ": " + identity.value + " in " + self.scope
            prior += identity.checks
            path = Path(
                path.value,
                path.units + identity.units,
                path.checks + identity.checks,
                path.evidence + identity.evidence,
                resumed=path.resumed,
            )
        verdict = self.flow.step("binding", note, [row["unit"]], prior)
        outcome = path.extend(value, row, self.flow.seq)
        assessment = digest(canonical([self.version, row["occurrence"], outcome.evidence, note]))
        self.assessments[self.flow.seq] = assessment
        if verdict != "YES":
            self.withdrawn.add(assessment)
        live = assessment not in self.withdrawn
        self.issue(
            "binding",
            note,
            outcome.evidence,
            outcome.checks,
            "closed" if live else "unclear",
        )
        if not live:
            if not alternative:
                self.block("unverified_binding", note, outcome)
            return None
        return outcome

    def declarations(self, term):
        """Use the same scope test for establishing and excluding a type."""
        rows = [
            r
            for r in self.rows("identity")
            if r["state"] == "candidate" and display(r["subject"]) == display(term)
        ]
        names = {r["subject"] for r in rows}
        competing = bool(rows) and any(
            display(other) == display(term) and other not in names
            for (other,) in self.db.execute("""SELECT subject FROM ev_candidates
                WHERE scope='' AND predicate='identity' AND producer='original-v1' ORDER BY id""")
        )
        return rows, competing

    def identify(self, path, term, expected, side, identities, *, defer_failure=False):
        state = occ.type_state(term, expected)
        if state == "candidate":
            return term
        if state == "unresolved_type":
            if term.startswith(("she[", "he[")) and expected != "person":
                self.block("type", term, path)
                return None
            name = expected + "[" + display(term) + "]"
            declarations, competing = self.declarations(term)
            if competing:
                self.block("unresolved_scope", term, path)
                return None
            if any(r["subject"] != name for r in declarations):
                reason = (
                    "unverified_binding"
                    if (expected, term) in self.unclear_types
                    else "unresolved_type"
                )
                self.block(reason, term, path)
                return None
            if declarations:
                choices = []
                for row in declarations:
                    identity = self.admit(Path(name), row, name, alternative=True)
                    if identity:
                        choices.append((side, identity))
                if choices:
                    identities.append(choices)
                    return name
                if defer_failure:
                    self.unclear_types.add((expected, term))
                else:
                    self.block("unverified_binding", name, path)
                return None
        self.block(state, term, path)
        return None

    def bindings(self, path, row, value, choices):
        # Consume each combination in its own turn. An accepted copy
        # cannot retroactively substitute for a withdrawn predecessor.
        for identities in product(*choices):
            bound = self.admit(path, row, value, identities)
            if bound:
                yield bound

    def potential_type(self, term, kind):
        state = occ.type_state(term, kind)
        if state != "unresolved_type":
            return state == "candidate"
        if term.startswith(("she[", "he[")) and kind != "person":
            return False
        return True

    def wrong_type(self, term, kind):
        if term.casefold() in ("she", "he"):
            return kind != "person"
        return bool(
            kind != "length" and occ.REF.fullmatch(term) and not self.potential_type(term, kind)
        )

    def exclusion(self, kind, term):
        """An incompatible declaration is evidence, not an index filter."""
        if term is None or occ.type_state(term, kind) != "unresolved_type":
            return
        declarations, competing = self.declarations(term)
        if (
            competing
            or len({r["subject"] for r in declarations}) != 1
            or occ.type_state(declarations[0]["subject"], kind) == "candidate"
        ):
            return
        checked = False
        for r in declarations:
            name = r["subject"]
            proof = self.admit(Path(name), r, name, alternative=True)
            if proof:
                checked = True
                yield proof
        if not checked:
            self.unclear_types.add((kind, term))

    def alias_index(self, kind, root):
        """Project possible original endpoints into each applicable type.

        Discovery cannot supply the type to a join. Each admitted link
        still needs checked declarations and the original alias statement.
        """
        if kind not in self.projected:
            projected = defaultdict(list)
            for r in self.db.execute(
                """SELECT * FROM ev_candidates
                WHERE producer='original-v1' AND predicate='alias' AND scope IN ('',?) ORDER BY id""",
                (self.scope,),
            ):
                terms = (r["subject"], r["object"])
                pair = []
                for term in terms:
                    if pronoun(term) and (kind == "person" or term.casefold() in {"it", "they"}):
                        pair.append(None)
                    elif self.potential_type(term, kind):
                        pair.append(kind + "[" + display(term) + "]")
                if len(pair) != 2:
                    continue
                for endpoint in dict.fromkeys(pair):
                    projected[endpoint].append((*pair, r))
            self.projected[kind] = projected

        # A disconnected declaration cannot affect this query. Follow the
        # reachable frontier, stopping expansion at each checked exclusion.
        projected = self.projected[kind]
        edges = self.components[kind]
        visited = self.visited[kind]
        queue = deque([root, None])
        while queue:
            current = queue.popleft()
            for a, b, r in projected.get(current, ()):
                if r["id"] in visited:
                    continue
                visited.add(r["id"])
                terms = (r["subject"], r["object"])
                proofs = tuple(
                    proof for t in dict.fromkeys(terms) for proof in self.exclusion(kind, t)
                )
                if proofs:
                    self.excluded[kind].append(((a, b), proofs))
                    self.excluded_links[kind, r["id"]] = proofs
                    continue
                # A bare pronoun can join any named component. A named
                # pair may still need allocation across possible types.
                if None in (a, b):
                    queue.extend(projected)
                else:
                    queue.extend((a, b))
                if None in (a, b) or (
                    not r["scope"]
                    and all(occ.type_state(t, kind) == "unresolved_type" for t in terms)
                ):
                    self.wildcards[kind][r["id"]] = (a, b)
                    continue
                edges[a].append((a, b, r))
                if a != b:
                    edges[b].append((a, b, r))
        return edges

    def distinct_proofs(self, kind, start, end):
        """Restore excluded links wherever distinctness still holds.

        Only the remaining cut needs to be supported by declaration
        receipts. This leaves unrelated checks out of a dispute.
        """
        if not self.excluded[kind]:
            return
        required, optional, slots, universe, permit = self.alias_inputs(kind, start)
        universe.add(end)
        # Restoring a frontier can expose a previously unreachable
        # interior. Include its possible edges without admitting them.
        for rows in self.projected[kind].values():
            for a, b, r in rows:
                if r["id"] not in self.visited[kind]:
                    optional.add((a, b))
                    universe.update((a, b))
        # Restore ALL unsupported edges before minimizing the live cut.
        # If even one stale proof is unavoidable, the witness reopens.
        frontier = [(pair, self.preferred(proofs)) for pair, proofs in self.excluded[kind]]
        for pair, proof in sorted(frontier, key=lambda item: not self.withdrawn_proof(item[1])):
            names = universe.union(t for t in pair if t is not None)
            more = (*slots, pair)
            if any(
                end in connected(edges, start)
                for _, edges in assignments(required, optional, more, names, permit)
            ):
                yield proof
            else:
                universe, slots = names, more

    def aliases(self, path):
        """Use checked equivalence in both directions.

        Orientations matter only for diagnosing an ungrounded reference
        cycle or two incompatible proposed canonical IDs. Parallel originals
        and two branches converging on one declaration are not cycles.
        """
        if path in self.alias_cache:
            return self.alias_cache[path]
        # Distinct proof paths to the same identifier survive independently.
        # Extend simple paths only, retaining back edges for cycle checks.
        seen = {path.value: [path]}
        queue = deque([(path, frozenset([path.value]))])
        arcs = defaultdict(set)
        handled = set()
        checked = []
        ref = occ.REF.fullmatch(path.value)
        if not ref:
            return seen, False
        kind = ref[1]
        index = self.alias_index(kind, path.value)
        while queue:
            current, trail = queue.popleft()
            for a, b, r in index.get(current.value, ()):
                other = a if b == current.value else b
                if not r["scope"] or (other in trail and r["id"] in handled):
                    continue
                handled.add(r["id"])
                identities = []
                if not self.identify(current, r["subject"], kind, "subject", identities):
                    continue
                if not self.identify(current, r["object"], kind, "object", identities):
                    continue
                for bound in self.bindings(current, r, other, identities):
                    # Equivalence is consumed when suppressing an alternative,
                    # even when the writer cites only the direct positive path.
                    self.alias_receipts.update(bound.checks)
                    self.directed.append((a, b, bound))
                    self.links[a].append((b, bound))
                    self.links[b].append((a, bound))
                    checked.append((r["unit"], bound.checks[-1], r["id"]))
                    arcs[a].add(b)
                    if other not in trail:
                        self.trails[path, bound] = trail | {other}
                        self.trail_checks[path, bound] = (
                            *self.trail_checks.get((path, current), ()),
                            bound.checks[-1],
                        )
                        seen.setdefault(other, []).append(bound)
                        queue.append((bound, trail | {other}))
        indegree = dict.fromkeys(seen, 0)
        for targets in arcs.values():
            for t in targets:
                indegree[t] += 1
        pending = deque(t for t, n in indegree.items() if not n)
        while pending:
            for t in arcs[pending.popleft()]:
                indegree[t] -= 1
                if not indegree[t]:
                    pending.append(t)
        if sum(not arcs[name] for name in seen) <= 1:
            self.possible(path.value)
            if path.value in self.forks:
                self.block("unresolved_scope", path.value, path)
        # A failed reverse lookup cannot split an already checked
        # component. Its receipts are still revalidated before publication.
        labels = {self.equivalent.get(name, name) for name in seen}
        component = min(labels)
        for name, label in self.equivalent.items():
            if label in labels:
                self.equivalent[name] = component
        for name in seen:
            self.equivalent[name] = component
        if any(indegree.values()):
            self.loop[path] = Path(
                path.value,
                path.units + tuple(t[0] for t in checked),
                path.checks + tuple(t[1] for t in checked),
                path.evidence + tuple(t[2] for t in checked),
            )
        self.alias_cache[path] = seen, any(indegree.values())
        return self.alias_cache[path]

    def canonical_outputs(self, observations, prior):
        # Choose a spelling for writing, but compare opposing claims under
        # every checked spelling. Failure to reach the writer's choice cannot
        # discard an independent path to a shared referent.
        known = {}
        resolved = []
        witnesses = defaultdict(list)
        supported = {p.value for p, r in chain(prior, observations) if r.atom.field.positive}
        for path, review in sorted(
            observations, key=lambda item: (not item[1].atom.field.positive, item[0].value)
        ):
            if not review.atom.field.positive and supported.isdisjoint(self.possible(path.value)):
                self.issue("compatible", path.value, path.evidence, path.checks, "distinct object")
                resolved.append((path, review))
                continue
            names, _ = self.aliases(path)
            target = known.get(path.value, path.value)
            for name, paths in names.items():
                known[name] = target
                for proof in paths:
                    self.subjects[proof] = self.subjects[path]
                    translated = adj.Review(
                        adj.Atom(review.atom.field, symbol(name)),
                        tuple(unique([*review.sources, *(str(i) for i in proof.evidence)])),
                        "supported",
                    )
                    witnesses[name].append((proof, translated))
                    if name == target:
                        resolved.append((proof, translated))
            if target not in names:
                self.block("unverified_binding", path.value, path)
        return resolved, witnesses

    def possible(self, term):
        # Include uncertain links only to detect a material open question.
        # This closure can neither authorize identity nor prove opposition.
        if term not in self.possible_names:
            ref = occ.REF.fullmatch(term)
            if not ref:
                return frozenset((term,))
            names, fork = alias_options(term, *self.alias_inputs(ref[1], term))
            for pair, proofs in self.excluded[ref[1]]:
                if None in pair or not names.isdisjoint(pair):
                    self.exclusion_checks.add(proofs)
            if fork:
                self.forks.add(term)
            self.possible_names[term] = names
        return self.possible_names[term]

    def alias_inputs(self, kind, term):
        index = self.alias_index(kind, term)
        required = set()
        optional = set()
        universe = {term}
        for name, rows in index.items():
            universe.add(name)
            for a, b, r in rows:
                (required if r["scope"] else optional).add((a, b))
        if self.wildcards[kind]:
            for r in self.db.execute(
                """SELECT subject,object FROM ev_candidates
                WHERE scope IN ('',?) AND producer='original-v1'""",
                (self.scope,),
            ):
                for endpoint in r:
                    if self.potential_type(endpoint, kind):
                        universe.add(kind + "[" + display(endpoint) + "]")
        engine = getattr(self.flow, "engine", None)
        permit = engine.permit if engine else getattr(self.flow, "permit", lambda: None)
        return required, optional, tuple(self.wildcards[kind].values()), universe, permit

    def joint_denial(self, src, dst, subject, values, start, end):
        # Both joins must hold at once. A single alias occurrence
        # cannot resolve two different pairs or take two different types.
        if not self.wildcards[src] or not self.wildcards[dst] or pronoun(start) or pronoun(end):
            return True
        if not occ.REF.fullmatch(start) or not occ.REF.fullmatch(end):
            return True

        def input_matches(edges):
            return any(same(start, name) for name in connected(edges, subject))

        def output_matches(edges):
            return any(same(end, name) for value in values for name in connected(edges, value))

        if src == dst:
            return any(
                input_matches(edges) and output_matches(edges)
                for _, edges in assignments(*self.alias_inputs(src, subject))
            )
        shared = sorted(self.wildcards[src].keys() & self.wildcards[dst].keys())
        if not shared:
            return True

        def can_match(kind, root, excluded, match):
            required, optional, _, universe, permit = self.alias_inputs(kind, root)
            slots = [pair for index, pair in self.wildcards[kind].items() if index not in excluded]
            return any(
                match(edges)
                for _, edges in assignments(required, optional, slots, universe, permit)
            )

        for allocation in product((False, True), repeat=len(shared)):
            left = {index for index, use in zip(shared, allocation) if use}
            if can_match(src, subject, set(shared) - left, input_matches) and can_match(
                dst, min(values), left, output_matches
            ):
                return True
        return False

    def follow(self, paths, levels, answers):
        """Advance fresh proofs. Keep each level's alternatives shared with
        subscriptions that may resume after a later property check.
        """
        for depth, (prop, results) in enumerate(levels):
            incoming = defaultdict(list)
            for path in paths:
                incoming[path.value].append(path)
            paths = unique(
                p
                for proofs in incoming.values()
                for p in self.expand(proofs, prop, levels[depth:], answers)
            )
            if not paths:
                return
            results.extend(paths)
        answers.extend(paths)

    def expand(self, paths, property_name, levels, answers):
        # One comparison domain per grounded subject, predicate, direction
        # and scope. Each incoming proof still consumes its own parents.
        path = paths[0]
        rule = occ.signature(property_name)
        task = self.target + property_name + " of " + path.value
        if not rule:
            self.block("unsupported_predicate", task, path)
            return []
        key, sig, reverse = rule
        left, right = ("object", "subject") if reverse else ("subject", "object")
        src, dst = (sig.object, sig.subject) if reverse else (sig.subject, sig.object)
        if occ.type_state(path.value, src) != "candidate":
            identities = []
            resolved = self.identify(path, path.value, src, "subject", identities)
            if not resolved:
                return []
            return self.expand(
                [proof for _, proof in identities[0]], property_name, levels, answers
            )
        observations = []
        field = adj.Field(
            path.value, key, *self.conditions, direction="inverse" if reverse else "forward"
        )
        exclusive = (field,) if (sig.unique_inverse if reverse else sig.exclusive) else ()
        # A query spelling is only the entry point. Compare at any
        # common typed ID on the two actually consumed subject paths.
        domain = (key, field.direction)
        self.properties[domain] = (property_name, src, dst, left, right, bool(exclusive))
        names = defaultdict(list)
        origins = {}
        for incoming in paths:
            component, _ = self.aliases(incoming)
            for label, proofs in component.items():
                names[label].extend(proofs)
                for proof in proofs:
                    origins[proof] = self.trails.get((incoming, proof), frozenset([label]))
        components = self.components_of(names)
        prior = [
            (p, r)
            for p, r in self.by_field[domain]
            if not self.components_of(self.subjects[p]).isdisjoint(components)
        ]

        type_errors = []
        quantity_errors = []
        rejected = set()

        def missing():
            if quantity_errors:
                self.block("quantity", task, quantity_errors[0], False)
            elif type_errors:
                # A rejected edge explains why this path failed. It
                # cannot close any missing prefix or ground a cycle.
                self.block("type", task, type_errors[0], False)
            for incoming in paths:
                cycle = incoming in self.loop
                self.block(
                    "cycle" if cycle else "missing_dependency",
                    task,
                    self.loop.get(incoming, incoming),
                    cycle,
                )

        uncertain = []
        inputs = self.possible(path.value)
        for candidate in self.db.execute(
            """SELECT * FROM ev_candidates WHERE producer='original-v1'
                    AND scope IN ('',?) AND predicate=? ORDER BY id""",
            (self.scope, key),
        ):
            term = candidate[left]
            if not (any(same(term, t) for t in inputs) or pronoun(term)):
                continue
            # A definite signature mismatch rejects this occurrence only.
            # Unknown identifiers must still enter identity resolution.
            wrong_input = self.wrong_type(term, src)
            if not wrong_input and dst == "length" and occ.measure(candidate[right]) is None:
                rejected.add(candidate["id"])
                self.issue("rejected", task, [candidate["id"]], path.checks, "invalid length")
                if candidate["scope"] and (pronoun(term) or any(same(term, t) for t in names)):
                    quantity_errors.append(path)
                continue
            if wrong_input or self.wrong_type(candidate[right], dst):
                rejected.add(candidate["id"])
                reason = "wrong input type" if wrong_input else "wrong output type"
                self.issue("rejected", task, [candidate["id"]], path.checks, reason)
                if candidate["scope"] and (pronoun(term) or any(same(term, t) for t in names)):
                    type_errors.append(path)
                continue
            pending_subject = not candidate["scope"] or not any(same(term, t) for t in names)
            if candidate["polarity"] > 0 and occ.type_state(term, src) == "unresolved_type":
                declarations, competing = self.declarations(term)
                if competing or {d["subject"] for d in declarations} != {
                    src + "[" + display(term) + "]"
                }:
                    # First test the supported values. This subject cannot
                    # contribute a path, but might still challenge one.
                    uncertain.append(candidate)
                    rejected.add(candidate["id"])
                    continue
            if pending_subject:
                uncertain.append(candidate)
            elif candidate["polarity"] > 0 and self.exclude_statement(path, candidate, field):
                rejected.add(candidate["id"])
                type_errors.append(path)
                continue
            if not candidate["scope"] or not self.potential_type(term, src):
                continue
            target = src + "[" + display(term) + "]"
            if target == path.value:
                continue
            # A locally reached name can still gain independent evidence.
            # Each local path already has a turn (or a deferred denial)
            # below, so exclude its precise route from later dispatch.
            for incoming in paths:
                done = {
                    self.trail_checks[incoming, proof]
                    for proof in names.get(target, ())
                    if (incoming, proof) in self.trail_checks
                }
                self.unmatched.append(
                    (domain, field, incoming, candidate, target, levels, answers, done)
                )
                self.issue(
                    "pending",
                    task,
                    [candidate["id"]],
                    incoming.checks,
                    "watching alternatives" if done else "awaiting identity",
                )

        def candidates(polarity):
            for base in chain.from_iterable(names.values()):
                exact = occ.matches(self.db, self.scope, base.value, key, reverse)
                other = (r for r in self.rows(key) if r[left] != base.value)
                for r in chain(exact, other):
                    if r["polarity"] == polarity and r["id"] not in rejected:
                        yield base, r, origins[base]

        for polarity in (1, -1):
            objects = defaultdict(set)
            if polarity < 0:
                for p, review in chain(prior, observations):
                    if review.atom.field.positive:
                        for subject in self.components_of(self.subjects[p]):
                            objects[subject].update(self.possible(p.value))
            for base, r, subjects in candidates(polarity):
                term = r[left]
                if not same(term, base.value):
                    if r[right] == base.value and r["state"] == "type":
                        reversed_endpoints = src != dst and occ.type_state(term, dst) == "candidate"
                        reason = (
                            "reversed endpoints" if reversed_endpoints else "wrong endpoint type"
                        )
                        self.issue("rejected", task, [r["id"]], base.checks, reason)
                        if reversed_endpoints:
                            type_errors.append(base)
                    continue
                possible_objects = (
                    set().union(*(objects[s] for s in self.components_of(subjects)))
                    if polarity < 0
                    else set()
                )
                if polarity < 0 and (
                    not possible_objects or disjoint(r[right], possible_objects, dst)
                ):
                    if same(r[left], base.value):
                        self.deferred[domain].append((base, r, subjects, field))
                        self.issue("deferred", task, [r["id"]], base.checks, "awaiting positive")
                    continue
                observations.extend(
                    self.check_statement(base, r, subjects, field, uncertain=uncertain)
                )
        originals = observations
        observations, witnesses = self.canonical_outputs(observations, prior)
        positives = {p.value for p, r in observations if r.atom.field.positive}
        possible = set()
        for val in sorted(positives):
            if val in possible:
                # Distinct checked spellings can be incompatible only if
                # every possible identity resolution keeps them distinct.
                self.block("unresolved_scope", task, path)
            possible.update(self.possible(val))
        for p, r in observations:
            if not r.atom.field.positive and p.value not in positives and p.value in possible:
                self.block("unresolved_scope", task, p)
        for candidate in uncertain:
            if not positives and candidate["polarity"] < 0:
                self.issue("compatible", task, [candidate["id"]], [], "no positive to challenge")
                continue
            obj = candidate[right]
            if candidate["polarity"] < 0 and disjoint(obj, possible, dst):
                self.issue("compatible", task, [candidate["id"]], [], "distinct object")
                continue
            if candidate["polarity"] < 0 and not self.joint_denial(
                src, dst, path.value, positives, candidate[left], obj
            ):
                self.issue("compatible", task, [candidate["id"]], [], "disjoint assignments")
                continue
            # Check agreement first, including a declared object. A
            # subject exclusion is needed only if the value can matter.
            proofs = ()
            if dst == "length":
                obj = occ.measure(obj)
            elif occ.type_state(obj, dst) == "unresolved_type":
                declarations, competing = self.declarations(obj)
                target = dst + "[" + display(obj) + "]"
                if not competing and {r["subject"] for r in declarations} == {target}:
                    choices = []
                    obj = self.identify(path, obj, dst, right, choices, defer_failure=True)
                    if choices:
                        proofs = tuple(p for _, p in choices[0])
                else:
                    obj = None
            elif occ.type_state(obj, dst) != "candidate":
                obj = None
            # Ignore only a known-compatible value. A potential alias does
            # not establish agreement, but it can make a denial material.
            agrees = any(
                self.equivalent.get(obj, obj) == self.equivalent.get(x, x) for x in positives
            )
            if (
                not obj
                or not positives
                or (not agrees if candidate["polarity"] > 0 else obj in possible)
            ):
                if self.exclude_statement(path, candidate, field):
                    if candidate["scope"] and any(same(candidate[left], t) for t in names):
                        type_errors.append(path)
                    continue
                reason = (
                    "unresolved_identity"
                    if candidate["scope"] and pronoun(candidate[left])
                    else "unresolved_scope"
                )
                if (src, candidate[left]) in self.unclear_types or (
                    dst,
                    candidate[right],
                ) in self.unclear_types:
                    reason = "unverified_binding"
                elif (
                    candidate["scope"] and occ.type_state(candidate[left], src) == "unresolved_type"
                ):
                    reason = (
                        "unresolved_scope"
                        if self.declarations(candidate[left])[1]
                        else "unresolved_type"
                    )
                self.block(reason, task, path)
            else:
                if proofs:
                    self.exclusion_checks.add(proofs)
                self.issue(
                    "compatible",
                    task,
                    [candidate["id"], *(e for p in proofs for e in p.evidence)],
                    [c for p in proofs for c in p.checks],
                    "no change to checked value",
                )
        if not observations:
            missing()
            return []
        # Prior clauses can challenge an observation but cannot replace
        # this clause's consumed inputs for publication.
        current = unique(chain(originals, observations, *witnesses.values()))
        self.by_field[domain].extend(current)
        # Provisional conflicts cannot prune a downstream proof. Classify
        # them after all clauses and resumed paths have been examined.
        positive = self.successors(domain, field, originals if len(levels) > 1 else observations)
        if not positive:
            missing()
        return positive

    def successors(self, domain, field, observations):
        prop, _, _, _, _, is_exclusive = self.properties[domain]
        exclusive = (field,) if is_exclusive else ()
        task = self.target + prop + " of " + field.subject
        positive = {}
        for result, review in observations:
            if not review.atom.field.positive or result in positive:
                continue
            decision = adj.decide(
                {"value": field}, {"value": symbol(result.value)}, [review], exclusive=exclusive
            )
            if not decision["approved"]:
                self.block("unverified_binding", task, result)
                return []
            positive[result] = result
            self.issue("join", task, result.evidence, result.checks, "closed")
        return list(positive.values())

    def terminal_proofs(self, name):
        """An unresolved outgoing edge can still remove this terminal."""
        kind = occ.REF.fullmatch(name)[1]
        projected = self.projected[kind]
        receipts = []
        for a, b, r in chain(projected.get(name, ()), projected.get(None, ())):
            if a not in (name, None) or b == name:
                continue
            excluded = self.excluded_links.get((kind, r["id"]))
            if not excluded:
                return None
            proof = self.preferred(excluded)
            if self.withdrawn_proof(proof):
                return None
            receipts.append(proof)
        return receipts

    def check_forks(self):
        # Terminal status belongs to the final live graph. Another clause
        # may have supplied the outgoing edge missing on a local traversal.
        graph = defaultdict(set)
        outgoing = set()
        for a, b, proof in self.directed:
            if self.withdrawn_proof(proof):
                self.issue("reopened", a, proof.evidence, proof.checks, "unverified")
                self.block("unverified_binding", a, proof)
                continue
            outgoing.add(a)
            graph[a].add(b)
            graph[b].add(a)
        visited = set()
        for root in sorted(graph):
            if root in visited:
                continue
            component = connected(graph, root)
            visited.update(component)
            terminals = sorted(component - outgoing)
            if len(terminals) < 2:
                continue
            certain = [
                (t, proofs) for t in terminals if (proofs := self.terminal_proofs(t)) is not None
            ]
            if len(certain) < 2:
                self.block("unresolved_scope", root, Path(root))
                continue
            (a, left), (b, right) = certain[:2]
            bridge = (*self.bridge({a}, {b}), *left, *right)
            proof = Path(
                root,
                tuple(u for p in bridge for u in p.units),
                tuple(c for p in bridge for c in p.checks),
                tuple(e for p in bridge for e in p.evidence),
            )
            self.block("ambiguous", root, proof)

    def check_singularity(self, task, paths):
        # An ambiguous answer needs two still-live, demonstrably distinct
        # originals. A later clause can withdraw either or connect them.
        live = []
        for p in paths:
            if self.withdrawn_proof(p):
                self.issue("reopened", task, p.evidence, p.checks, "unverified")
                self.block("unverified_binding", task, p)
            else:
                live.append(p)
        unresolved = False
        for a, b in combinations(live, 2):
            if frozenset((a, b)) in self.incompatible:
                continue
            if self.equivalent.get(a.value, a.value) == self.equivalent.get(b.value, b.value):
                continue
            if b.value in self.possible(a.value) or a.value in self.possible(b.value):
                unresolved = True
                continue
            ref = occ.REF.fullmatch(a.value)
            premises = [a, b]
            if ref:
                premises.extend(self.distinct_proofs(ref[1], a.value, b.value))
            proof = Path(
                a.value,
                tuple(u for p in premises for u in p.units),
                tuple(c for p in premises for c in p.checks),
                tuple(e for p in premises for e in p.evidence),
            )
            if self.withdrawn_proof(proof):
                self.block("unverified_binding", task, proof)
                continue
            self.block("ambiguous", task, proof)
            return
        if unresolved:
            self.block("unresolved_scope", task, live[0])

    def exclude_statement(self, path, row, field):
        prop, src, dst, left, right, _ = self.properties[field.predicate, field.direction]
        proofs = tuple(
            p
            for kind, endpoint in ((src, row[left]), (dst, row[right]))
            for p in self.exclusion(kind, endpoint)
        )
        if not proofs:
            return False
        self.exclusion_checks.add(proofs)
        self.issue(
            "rejected",
            self.target + prop + " of " + field.subject,
            [row["id"], *(e for p in proofs for e in p.evidence)],
            [*path.checks, *(c for p in proofs for c in p.checks)],
            "incompatible declaration",
        )
        return True

    def check_statement(self, base, r, subjects, field, *, uncertain=None):
        prop, src, dst, left, right, _ = self.properties[field.predicate, field.direction]
        task = self.target + prop + " of " + field.subject
        term = r[left]
        require(same(term, base.value), "Mismatched scoped subject")
        # Negative statements only reach this point after a possibly
        # matching positive has been established, including on reopening.
        if r["polarity"] < 0 and self.exclude_statement(base, r, field):
            return
        identities = []
        defer = uncertain is not None and r["polarity"] > 0
        if not self.identify(base, term, src, left, identities, defer_failure=defer):
            if defer and (src, term) in self.unclear_types:
                uncertain.append(r)
            return
        if dst == "length":
            output = occ.measure(r[right])
            if not output:
                self.block("quantity", task, base)
                return
        else:
            output = self.identify(base, r[right], dst, right, identities)
            if not output:
                return
        for checked in self.bindings(base, r, output, identities):
            self.subjects[checked] = subjects
            atom = adj.Atom(replace(field, positive=r["polarity"] == 1), symbol(output))
            review = adj.Review(atom, (r["occurrence"] + "/" + str(r["id"]),), "supported")
            yield checked, review

    def compare(self, domain, prior, current):
        prop, _, dst, _, _, exclusive = self.properties[domain]
        pairs = set()
        for (first, a), (second, b) in chain(combinations(current, 2), product(prior, current)):
            common = self.components_of(self.subjects[first]) & self.components_of(
                self.subjects[second]
            )
            if not common:
                continue
            subject = min(self.subjects[first] & self.subjects[second] or self.subjects[first])
            opposite = a.atom.field.positive != b.atom.field.positive

            def comparable(atom, value):
                label = self.equivalent.get(value, value) if opposite else value
                return adj.Atom(replace(atom.field, subject=subject), symbol(label))

            left_atom = comparable(a.atom, first.value)
            right_atom = comparable(b.atom, second.value)
            distinct = second.value not in self.possible(
                first.value
            ) and first.value not in self.possible(second.value)
            if (
                adj.relation(left_atom, right_atom, exclusive=bool(exclusive) and distinct)
                is not adj.Relation.CONFLICT
            ):
                continue
            witness = frozenset(first.checks + second.checks)
            if witness in pairs:
                continue
            pairs.add(witness)
            task = self.target + prop + " of " + subject
            self.conflicts.append((task, subject, dst, first, second, opposite))
        return pairs

    def comparable_facts(self, domain):
        """Orient checked statements for comparison only.

        An inverse must be declared. Projections keep both original
        receipts and scope and can never advance a property path.
        """
        key, direction = domain
        yield from self.by_field.get(domain, ())
        if not occ.REGISTRY[key].inverse:
            return
        other = "forward" if direction == "inverse" else "inverse"
        for p, review in self.by_field.get((key, other), ()):
            field = replace(review.atom.field, subject=p.value, direction=direction)
            for name in sorted(self.subjects[p]):
                projected = replace(p, value=name, projection=direction)
                self.subjects[projected] = frozenset([p.value])
                yield projected, replace(review, atom=adj.Atom(field, symbol(name)))

    def routes(self, links, start, target, key):
        """Enumerate independent simple paths in this sealed pass."""
        queue = deque([(start, frozenset([start]), ())])
        while queue:
            name, visited, route = queue.popleft()
            for other, proof in links.get(name, ()):
                # An answer reached through this subscription cannot
                # provide a new independent bridge back into itself.
                if other in visited or key in proof.resumed or self.withdrawn_proof(proof):
                    continue
                if other == target:
                    yield (*route, proof)
                else:
                    queue.append((other, visited | {other}, (*route, proof)))

    def reopen_links(self):
        """Try each subscriber, original and checked route exactly once."""
        advanced = False
        links = {key: tuple(edges) for key, edges in self.links.items()}
        for domain, field, incoming, row, target, levels, answers, done in tuple(self.unmatched):
            names = frozenset((incoming.value, target))
            if len(self.components_of(names)) != 1:
                continue
            key = (domain, incoming.value, row["id"], len(levels))
            for bridge in self.routes(links, incoming.value, target, key):
                cursor = tuple(p.checks[-1] for p in bridge)
                if cursor in done:
                    continue
                done.add(cursor)
                advanced = True
                premises = (incoming, *bridge)
                # Preserve both the original subscription and the connecting
                # receipts. An unrelated alias check cannot replace its prefix.
                base = Path(
                    target,
                    tuple(u for p in premises for u in p.units),
                    tuple(c for p in premises for c in p.checks),
                    tuple(e for p in premises for e in p.evidence),
                    connectors=tuple(unique(p.checks[-1] for p in premises if p.checks)),
                    resumed=frozenset([key]).union(*(p.resumed for p in premises)),
                )
                self.issue("reopened", target, [row["id"]], base.checks, "reachable")
                if row["polarity"] < 0:
                    self.deferred[domain].append((base, row, names, field))
                    continue
                checked = list(self.check_statement(base, row, names, field))
                prior = self.by_field[domain]
                translated, witnesses = self.canonical_outputs(checked, prior)
                prior.extend(unique(chain(checked, translated, *witnesses.values())))
                results = self.successors(domain, field, checked if len(levels) > 1 else translated)
                levels[0][1].extend(results)
                if results:
                    self.follow(results, levels[1:], answers)
        return advanced

    def close_comparisons(self):
        """A later property can supply an earlier field's missing bridge.

        Each pass consumes a new route or a deferred denial. Checked
        output aliases can in turn make other originals reachable.
        """
        while True:
            advanced = self.reopen_links()
            for domain, pending in self.deferred.items():
                _, _, dst, _, right, _ = self.properties[domain]
                prior = list(self.comparable_facts(domain))
                objects = defaultdict(set)
                for p, review in prior:
                    if review.atom.field.positive:
                        for label in self.components_of(self.subjects[p]):
                            objects[label].update(self.possible(p.value))
                waiting = []
                for base, r, subjects, field in pending:
                    values = set().union(*(objects[s] for s in self.components_of(subjects)))
                    if not values or disjoint(r[right], values, dst):
                        waiting.append((base, r, subjects, field))
                        continue
                    advanced = True
                    checked = list(self.check_statement(base, r, subjects, field))
                    translated, witnesses = self.canonical_outputs(checked, prior)
                    self.by_field[domain].extend(
                        unique(chain(checked, translated, *witnesses.values()))
                    )
                self.deferred[domain] = waiting
            if not advanced:
                break
        self.conflicts.clear()
        for domain in self.properties:
            self.compare(domain, (), list(self.comparable_facts(domain)))
        self.incompatible = {
            frozenset((first, second)) for _, _, _, first, second, _ in self.conflicts
        }
        self.check_forks()
        for task, paths in self.singularities:
            if len({p.value for p in paths}) > 1:
                self.check_singularity(task, paths)
        for (predicate, _), remaining in self.deferred.items():
            for base, r, _, _ in remaining:
                self.issue("compatible", predicate, [r["id"]], base.checks, "no matching positive")

    def challenge(self):
        self.close_comparisons()
        # Unconditional independent pass. FOUND means the exact parser
        # did not account for a possible alternative, never a new fact.
        for (uid,) in self.db.execute("SELECT id FROM ev_units ORDER BY id"):
            answer = self.flow.step(
                "fallback",
                "Scope: " + self.scope,
                [uid],
                goal=adj.inquiry_question(self.flow.cfg, self.flow.goal),
                spec=(
                    "Is there an additional relevant binding outside the explicit scoped records? Return FOUND for an unresolved alternative, otherwise ABSENT.",
                    'root ::= "FOUND" | "ABSENT"',
                    10,
                ),
            )
            self.issue("fallback", self.target, [uid], [self.flow.seq], "scanned")
            if answer != "ABSENT":
                self.block("unverified_objection", self.target, Path("", (uid,), (self.flow.seq,)))


def resolve(flow, request):
    scope, groups = request
    search = Search(flow, scope)
    if not groups:
        search.block("unsupported_predicate", flow.goal, Path(""))
    fragment = flow.db.execute(
        "SELECT unit FROM ev_candidates WHERE producer='original-v1' AND predicate='fragment' ORDER BY id LIMIT 1"
    ).fetchone()
    if fragment:
        search.block("incomplete", search.target, Path("", (fragment[0],)))
    clauses = []
    for group in groups:
        answers = []
        search.problem = None
        for root, steps in group:
            levels = [(prop, []) for prop in steps]
            search.singularities.extend(levels)
            search.follow([Path(root)], levels, answers)
        search.singularities.append((flow.goal, answers))
        clauses.append((answers, search.problem))
    search.challenge()
    selected = [answers[0] for answers, _ in clauses if answers]
    failed = next((problem for answers, problem in clauses if not answers and problem), None)
    if blocker := search.resolve_objections():
        return blocker
    checks = unique(i for p in selected for i in p.checks)
    if reopened := search.revalidate(checks):
        return reopened
    if failed:
        return failed
    require(selected and len(selected) == len(groups), "Incomplete scoped proof")
    answer = " and ".join(display(p.value) for p in selected)
    ids = unique(i for p in selected for i in p.units)
    if len(answer) > 100:
        return dict(code="capacity", question=1)
    # Every field must be reachable from the writing turn via consumed
    # receipts. A list of cited sources alone cannot account for a conjunction.
    cumulative = display(selected[0].value)
    previous = selected[0].checks[-1]
    for p in selected[1:]:
        value = display(p.value)
        parents = [previous, p.checks[-1]]
        note = f"First verified value: {cumulative}\nSecond verified value: {value}"
        cumulative += " and " + value
        verdict = flow.step("entails", note + "\nConclusion: " + cumulative, parents=parents)
        checks.append(flow.seq)
        search.issue(
            "conjunction", cumulative, ids, parents, "closed" if verdict == "YES" else "unclear"
        )
        if verdict != "YES":
            return dict(code="unverified_join", question=1, spans=ids, checks=checks)
        previous = flow.seq
    return flow.finish(
        answer, [answer], checks, ids, "One verified result for every required field."
    )
