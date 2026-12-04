"""Source-authored benchmark definitions. These are evaluator labels, never prompts."""

from scripts.build_compositional_cases import BASE, CHECKOUTS
from scripts.test_new_repositories import save


def e(identity, path, owner, span=None, *, witnesses=None):
    return {
        "id": identity,
        "path": path,
        "owner": owner,
        **({"range": list(span)} if span else {}),
        **({"witness_lines": list(witnesses)} if witnesses else {}),
    }


def d(identity, kind, text, *sources, original=None):
    return {
        "id": identity,
        "kind": kind,
        "text": text,
        "evidence_ids": list(sources),
        **({"original_detail_id": original} if original else {}),
    }


def line(repo, path, text):
    hits = [
        i
        for i, value in enumerate((CHECKOUTS / repo / path).read_text().splitlines(), 1)
        if value.strip() == text
    ]
    if len(hits) != 1:
        raise ValueError((repo, path, text, hits))
    return hits[0]


def authored_cases():
    cases = []

    def add(repo, name, question, patterns, evidence, details, split="development", **extra):
        cases.append(
            dict(
                id=f"{repo}-{name}",
                repository=repo,
                split=split,
                question=question,
                answerable=True,
                patterns=patterns,
                evidence=evidence,
                details=details,
                **extra,
            )
        )

    cd, cc, ct, cg = ["src/click/" + x + ".py" for x in ("decorators", "core", "types", "globals")]
    add(
        "click",
        "context-wrappers",
        "Compare pass_context and pass_obj: what is prepended to the callback arguments, what is returned, and what happens when no current context exists? Include get_current_context(silent=True).",
        ["composed_hooks", "helper_flow", "exception_translation"],
        [
            e("context", cd, "pass_context"),
            e("object", cd, "pass_obj"),
            e("lookup", cg, "get_current_context"),
        ],
        [
            d(
                "context-arg",
                "argument",
                "pass_context prepends get_current_context() before forwarded positional arguments",
                "context",
                "lookup",
            ),
            d(
                "object-arg",
                "argument",
                "pass_obj prepends the current context's obj before forwarded positional arguments",
                "object",
                "lookup",
            ),
            d(
                "kwargs",
                "argument",
                "Both wrappers forward keyword arguments unchanged",
                "context",
                "object",
            ),
            d(
                "return",
                "return",
                "Both inner wrappers return the callback result",
                "context",
                "object",
            ),
            d(
                "caught",
                "exception",
                "A missing stack or empty stack is caught as AttributeError or IndexError",
                "lookup",
            ),
            d(
                "translated",
                "exception",
                "Without silent mode the caught lookup error becomes RuntimeError",
                "lookup",
            ),
            d(
                "cause",
                "exception",
                "That RuntimeError is explicitly chained from the caught lookup error",
                "lookup",
            ),
            d("silent", "return", "With silent=True a missing context returns None", "lookup"),
        ],
    )
    add(
        "click",
        "command-construction",
        "In the command decorator, how is the default command class chosen, how are explicit and decorated params combined, and which arguments construct the Command and establish its callback?",
        ["assignment_configuration", "constructor_kwargs", "helper_flow"],
        [e("decorator", cd, "command"), e("constructor", cc, "Command.__init__", (1094, 1094))],
        [
            d(
                "default",
                "assignment",
                "If cls is None the decorator selects Command as the command class",
                "decorator",
            ),
            d(
                "params",
                "assignment",
                "An explicit non-None params list is used as the starting list",
                "decorator",
            ),
            d(
                "decorated",
                "order",
                "Recorded __click_params__ are appended in reversed order after existing params",
                "decorator",
            ),
            d(
                "callback",
                "argument",
                "The original function f is passed as callback=f",
                "decorator",
            ),
            d(
                "construct",
                "construction",
                "The selected class receives name=cmd_name, callback=f, params=params, and expanded **attrs",
                "decorator",
            ),
            d(
                "store",
                "assignment",
                "Command.__init__ stores the callback on self.callback",
                "constructor",
            ),
            d(
                "return",
                "return",
                "The decorator returns the constructed command object",
                "decorator",
            ),
        ],
    )
    add(
        "click",
        "option-names",
        "In Option._parse_decls, how do an explicit identifier and inferred long-option name determine the destination, how are hyphens normalized, and how are flag aliases returned?",
        ["alias_mapping"],
        [e("parse", cc, "Option._parse_decls")],
        [
            d(
                "explicit",
                "alias",
                "A declaration that is an identifier supplies the explicit destination name",
                "parse",
            ),
            d(
                "duplicate",
                "exception",
                "A second identifier destination raises TypeError",
                "parse",
            ),
            d(
                "long",
                "order",
                "When no explicit name exists, candidates with longer option prefixes are preferred",
                "parse",
            ),
            d(
                "normalize",
                "alias",
                "The inferred candidate name replaces hyphens with underscores and is lowercased",
                "parse",
            ),
            d(
                "aliases",
                "return",
                "Returns destination name, primary option spellings, and secondary option spellings separately",
                "parse",
            ),
        ],
    )
    unprocessed = line(
        "click", ct, "UNPROCESSED: t.Final[UnprocessedParamType] = UnprocessedParamType()"
    )
    add(
        "click",
        "unprocessed",
        "What object configures UNPROCESSED, and how do ParamType.__call__ and UnprocessedParamType.convert handle None versus a non-None value and forward param/ctx?",
        ["assignment_configuration", "pass_through", "helper_flow"],
        [
            e("binding", ct, "<module>", (unprocessed, unprocessed)),
            e("call", ct, "ParamType.__call__"),
            e("convert", ct, "UnprocessedParamType.convert"),
        ],
        [
            d(
                "binding",
                "assignment",
                "UNPROCESSED is assigned an instance of UnprocessedParamType",
                "binding",
            ),
            d(
                "none",
                "return",
                "ParamType.__call__ returns None for None without calling convert",
                "call",
            ),
            d(
                "forward",
                "argument",
                "For a non-None value __call__ passes value, param, and ctx to self.convert",
                "call",
            ),
            d(
                "identity",
                "return",
                "UnprocessedParamType.convert returns the incoming value unchanged",
                "convert",
            ),
            d("result", "return", "__call__ returns the converter result", "call", "convert"),
        ],
    )

    wm, wr, wc = ["src/werkzeug/routing/" + x + ".py" for x in ("map", "rules", "converters")]
    add(
        "werkzeug",
        "converter-binding",
        "For the default and string converter names, how does Map configure aliases and instance overrides, and how does Rule.get_converter pass map, positional args, and kwargs to the selected converter? What happens to a value in inherited BaseConverter.to_python?",
        [
            "assignment_configuration",
            "alias_mapping",
            "constructor_kwargs",
            "helper_flow",
            "pass_through",
        ],
        [
            e("defaults", wm, "Map", (93, 101)),
            e("map-init", wm, "Map.__init__", (138, 141)),
            e("lookup", wr, "Rule.get_converter"),
            e("identity", wc, "BaseConverter.to_python"),
        ],
        [
            d(
                "aliases",
                "alias",
                "The default and string names both refer to UnicodeConverter in Map.default_converters",
                "defaults",
            ),
            d(
                "copy",
                "assignment",
                "Each Map starts with a dict copy of its default converters",
                "map-init",
            ),
            d(
                "override",
                "assignment",
                "A truthy supplied converters mapping updates that instance copy",
                "map-init",
            ),
            d("unknown", "exception", "An unknown converter name raises LookupError", "lookup"),
            d(
                "construct",
                "construction",
                "The selected converter is called with self.map, expanded *args, and expanded **kwargs",
                "lookup",
            ),
            d(
                "identity",
                "return",
                "Inherited BaseConverter.to_python returns its incoming value unchanged",
                "identity",
            ),
        ],
    )
    add(
        "werkzeug",
        "rule-copy",
        "In Rule.empty and get_empty_kwargs, which class and positional argument create the copy, how are defaults copied when present or absent, and how are endpoint, alias, and remaining options forwarded?",
        ["constructor_kwargs", "helper_flow"],
        [e("empty", wr, "Rule.empty"), e("options", wr, "Rule.get_empty_kwargs")],
        [
            d(
                "class",
                "construction",
                "empty constructs type(self), preserving the concrete rule class",
                "empty",
            ),
            d("positional", "argument", "self.rule is the first positional argument", "empty"),
            d(
                "kwargs",
                "construction",
                "The mapping returned by get_empty_kwargs is expanded as keyword arguments",
                "empty",
                "options",
            ),
            d(
                "defaults",
                "assignment",
                "Truthy defaults are copied with dict(self.defaults)",
                "options",
            ),
            d(
                "absent",
                "return",
                "Falsy defaults produce defaults=None in the forwarded mapping",
                "options",
            ),
            d(
                "forward",
                "argument",
                "The mapping forwards endpoint and alias from self.endpoint and self.alias",
                "options",
            ),
        ],
    )
    add(
        "werkzeug",
        "integer-errors",
        "In IntegerConverter.to_python, what are the fixed-digit, integer-conversion, and range failure paths, which error is chained, and what is returned on success?",
        ["exception_translation"],
        [e("convert", wc, "IntegerConverter.to_python")],
        [
            d(
                "digits",
                "condition",
                "When fixed_digits is set, a mismatch in length after removing a leading minus raises ValidationError",
                "convert",
            ),
            d("caught", "exception", "ValueError from int(value) is caught", "convert"),
            d(
                "translated",
                "exception",
                "That caught conversion error becomes ValidationError",
                "convert",
            ),
            d(
                "chained",
                "exception",
                "The conversion ValidationError is explicitly raised from the caught ValueError",
                "convert",
            ),
            d(
                "bounds",
                "condition",
                "A configured min or max rejects values outside its inclusive bound",
                "convert",
            ),
            d("return", "return", "A successful conversion returns value_num", "convert"),
        ],
    )
    add(
        "werkzeug",
        "converter-arguments",
        "How does parse_converter_args use _pythonize to divide positional and named values, which literal names are recognized, and in what order are numeric conversions tried before returning a string?",
        ["assignment_configuration", "helper_flow"],
        [
            e("parse", wr, "parse_converter_args"),
            e("pythonize", wr, "_pythonize"),
            e("constants", wr, "<module>", (84, 84)),
        ],
        [
            d(
                "constants",
                "assignment",
                "The named literals None, True, and False map to their Python values",
                "constants",
                "pythonize",
            ),
            d(
                "order",
                "order",
                "For other values _pythonize attempts int before float",
                "pythonize",
            ),
            d(
                "failure",
                "exception",
                "A numeric converter ValueError is ignored so the next conversion path can be tried",
                "pythonize",
            ),
            d(
                "string",
                "return",
                "After unsuccessful numeric conversions, matching outer quotes are stripped before returning str(value)",
                "pythonize",
            ),
            d(
                "positional",
                "argument",
                "An item without a name appends its converted value to args",
                "parse",
            ),
            d(
                "named",
                "alias",
                "A named item stores its converted value under that parsed name in kwargs",
                "parse",
            ),
            d("return", "return", "The parser returns tuple(args) and kwargs", "parse"),
        ],
    )

    pm, pd, pc, pi, pr = [
        "src/pluggy/" + x + ".py"
        for x in ("_manager", "_decorators", "_config", "_impl", "_result")
    ]
    add(
        "pluggy",
        "monitor-composition",
        "In PluginManager.add_hookcall_monitoring, how is the existing hook executor wrapped, in what order do before, oldcall, and after run, how are results/errors recovered, and what does undo restore?",
        ["assignment_configuration", "composed_hooks", "helper_flow"],
        [
            e("monitor", pm, "PluginManager.add_hookcall_monitoring"),
            e("capture", pr, "Result.from_call"),
            e("recover", pr, "Result.get_result"),
        ],
        [
            d(
                "capture",
                "assignment",
                "oldcall captures the current self._inner_hookexec before installing the wrapper",
                "monitor",
            ),
            d("before", "order", "before runs before the captured old executor", "monitor"),
            d(
                "forward",
                "argument",
                "oldcall receives hook_name, hook_impls, caller_kwargs, and firstresult",
                "monitor",
            ),
            d(
                "after",
                "order",
                "after receives the Result outcome after oldcall is captured by Result.from_call",
                "monitor",
                "capture",
            ),
            d(
                "return",
                "return",
                "The wrapper returns outcome.get_result(), returning the stored result when no exception exists",
                "monitor",
                "recover",
            ),
            d(
                "exception",
                "exception",
                "get_result re-raises a stored exception with its saved traceback",
                "recover",
            ),
            d(
                "undo",
                "assignment",
                "The returned undo function restores self._inner_hookexec to oldcall",
                "monitor",
            ),
        ],
    )
    add(
        "pluggy",
        "implementation-alias",
        "How does HookimplMarker record specname while preserving the decorated function, and how does PluginManager.register choose between specname and the attribute name when constructing and locating a hook implementation?",
        ["alias_mapping", "composed_hooks", "helper_flow"],
        [
            e("marker", pd, "HookimplMarker.__call__"),
            e("register", pm, "PluginManager.register", (220, 238)),
        ],
        [
            d(
                "record",
                "assignment",
                "The marker stores specname in the options under project_name + '_impl' on the function",
                "marker",
            ),
            d(
                "preserve",
                "return",
                "The marker's inner decorator returns the same function object",
                "marker",
            ),
            d(
                "deferred",
                "return",
                "With function=None the marker returns the inner decorator rather than executing a hook",
                "marker",
            ),
            d(
                "construct",
                "construction",
                "Registration constructs HookImpl(plugin, plugin_name, method, hookimpl_opts)",
                "register",
            ),
            d(
                "alias",
                "alias",
                "Registration uses a truthy specname as hook_name, otherwise attr_name",
                "register",
            ),
            d(
                "lookup",
                "argument",
                "That hook_name is used to look up the hook on self.hook",
                "register",
            ),
        ],
    )
    add(
        "pluggy",
        "option-normalization",
        "What defaults does normalize_hookimpl_opts add, do existing option values survive, what does it return, and how does HookImpl.__init__ preserve and expose the options?",
        ["assignment_configuration", "pass_through", "helper_flow"],
        [
            e("normalize", pc, "normalize_hookimpl_opts"),
            e("implementation", pi, "HookImpl.__init__"),
        ],
        [
            d(
                "flags",
                "assignment",
                "Missing tryfirst, trylast, wrapper, hookwrapper, and optionalhook options default to False",
                "normalize",
            ),
            d("name", "assignment", "A missing specname defaults to None", "normalize"),
            d(
                "preserve",
                "return",
                "setdefault preserves option values that are already present",
                "normalize",
            ),
            d(
                "return",
                "return",
                "Normalization mutates the supplied mapping and implicitly returns None",
                "normalize",
            ),
            d(
                "identity",
                "assignment",
                "HookImpl stores the same supplied options mapping as self.opts",
                "implementation",
            ),
            d(
                "flags-copy",
                "assignment",
                "HookImpl initializes its wrapper and ordering fields from that mapping",
                "implementation",
            ),
        ],
    )
    add(
        "pluggy",
        "result-replacement",
        "How does Result.from_call capture a successful value or BaseException, how does get_result recover it, and what does force_result change after an error?",
        ["helper_flow", "pass_through"],
        [
            e("capture", pr, "Result.from_call"),
            e("init", pr, "Result.__init__"),
            e("get", pr, "Result.get_result"),
            e("force", pr, "Result.force_result"),
        ],
        [
            d(
                "success",
                "return",
                "from_call stores the value returned by invoking func()",
                "capture",
            ),
            d(
                "catch",
                "exception",
                "from_call catches BaseException and stores it instead of immediately re-raising",
                "capture",
            ),
            d(
                "traceback",
                "assignment",
                "The Result constructor preserves the original exception traceback",
                "init",
            ),
            d(
                "recover",
                "return",
                "get_result returns the stored result when no exception is present",
                "get",
            ),
            d(
                "raise",
                "exception",
                "get_result raises a stored exception with the saved traceback",
                "get",
            ),
            d("force-value", "assignment", "force_result replaces the stored result", "force"),
            d(
                "force-clear",
                "assignment",
                "force_result clears the stored exception and traceback",
                "force",
            ),
        ],
    )

    bb = "src/blinker/base.py"
    add(
        "blinker",
        "namespace-binding",
        "How is the module-level signal callable bound to a namespace, what is returned on a repeated name, and how are a new signal's name and doc passed into its construction?",
        ["assignment_configuration", "alias_mapping", "helper_flow"],
        [
            e("binding", bb, "<module>", (503, 503)),
            e("alias", bb, "<module>", (508, 508)),
            e("namespace", bb, "Namespace.signal"),
            e("named", bb, "NamedSignal.__init__"),
            e("signal-init", bb, "Signal.__init__", (73, 75)),
        ],
        [
            d(
                "namespace",
                "assignment",
                "default_namespace is assigned a Namespace instance",
                "binding",
            ),
            d(
                "alias",
                "alias",
                "The module signal name is assigned default_namespace.signal",
                "alias",
            ),
            d(
                "new",
                "construction",
                "A missing namespace key constructs NamedSignal(name, doc)",
                "namespace",
            ),
            d(
                "existing",
                "return",
                "An existing name returns the same stored signal without reconstructing it",
                "namespace",
            ),
            d("name", "assignment", "NamedSignal stores name on self.name", "named"),
            d(
                "doc",
                "argument",
                "NamedSignal passes doc to Signal.__init__, which sets __doc__ only when doc is truthy",
                "named",
                "signal-init",
            ),
        ],
        "holdout",
    )
    add(
        "blinker",
        "send-paths",
        "In Signal.send, what happens when muted, how do synchronous and coroutine receivers get sender/kwargs, when is RuntimeError raised, and what results are returned?",
        ["composed_hooks", "helper_flow", "pass_through"],
        [e("send", bb, "Signal.send")],
        [
            d(
                "muted",
                "return",
                "A muted signal returns an empty list before receiver iteration",
                "send",
            ),
            d("receivers", "argument", "send iterates self.receivers_for(sender)", "send"),
            d(
                "sync",
                "argument",
                "A synchronous receiver is called with sender and expanded keyword arguments",
                "send",
            ),
            d(
                "missing-wrapper",
                "exception",
                "A coroutine receiver with no _async_wrapper raises RuntimeError",
                "send",
            ),
            d(
                "async",
                "argument",
                "A coroutine receiver is adapted by _async_wrapper(receiver), then called with sender and expanded kwargs",
                "send",
            ),
            d("result", "return", "Returns a list of (receiver, result) pairs", "send"),
        ],
        "holdout",
    )
    add(
        "blinker",
        "connect-decorator",
        "How does Signal.connect_via create a decorator, which receiver/sender/weak arguments are passed to connect, what object is returned, and how does connect store weak versus strong receivers?",
        ["composed_hooks", "helper_flow"],
        [e("decorator", bb, "Signal.connect_via"), e("connect", bb, "Signal.connect", (107, 118))],
        [
            d("deferred", "return", "connect_via returns its inner decorator", "decorator"),
            d(
                "arguments",
                "argument",
                "The decorator calls self.connect(fn, sender, weak)",
                "decorator",
            ),
            d("identity", "return", "The decorator returns the same fn object", "decorator"),
            d("default", "argument", "connect_via defaults weak to False", "decorator"),
            d(
                "weak",
                "assignment",
                "With weak=True connect stores make_ref(receiver, cleanup) under the receiver id",
                "connect",
            ),
            d(
                "strong",
                "assignment",
                "With weak=False connect stores the receiver itself",
                "connect",
            ),
        ],
        "holdout",
    )
    ci, ch = "src/cachetools/__init__.py", "src/cachetools/_cached.py"
    add(
        "cachetools",
        "uncached-decorator",
        "For cached(cache=None, info=False), which wrapper path is chosen, how are callback arguments/results handled, what does cache_clear do, and which cache metadata is attached?",
        ["assignment_configuration", "composed_hooks", "helper_flow", "pass_through"],
        [
            e("decorator", ci, "cached"),
            e("select", ch, "_wrapper", witnesses=[244, 252, 263, 264, 265, 274, 276, 280]),
            e("uncached", ch, "_uncached"),
        ],
        [
            d(
                "dispatch",
                "argument",
                "cached passes func, cache, key, lock, and condition to _wrapper when info=False",
                "decorator",
            ),
            d(
                "select",
                "assignment",
                "With no info callable and cache=None, _wrapper selects _uncached(func)",
                "select",
            ),
            d(
                "forward",
                "argument",
                "The uncached wrapper calls func with unchanged *args and **kwargs",
                "uncached",
            ),
            d(
                "result",
                "return",
                "The uncached wrapper returns the callback result without caching it",
                "uncached",
            ),
            d(
                "clear",
                "return",
                "The uncached cache_clear callable returns None and does not clear a cache",
                "uncached",
            ),
            d(
                "metadata",
                "assignment",
                "The returned wrapper exposes cache=None and cache_info=None",
                "select",
            ),
        ],
        "holdout",
    )
    add(
        "cachetools",
        "lru-get",
        "In LRUCache.__getitem__, how is the base lookup used, when is recency touched, what does the default missing path do, and how does __touch update ordering?",
        ["helper_flow", "pass_through"],
        [
            e("lru", ci, "LRUCache.__getitem__"),
            e("lookup", ci, "Cache.__getitem__"),
            e("missing", ci, "Cache.__missing__"),
            e("touch", ci, "LRUCache.__touch"),
        ],
        [
            d(
                "lookup",
                "argument",
                "The bound default cache_getitem is Cache.__getitem__ and is called with self and key",
                "lru",
            ),
            d(
                "touch",
                "condition",
                "Recency is touched only when the key is present after the base lookup",
                "lru",
            ),
            d(
                "missing",
                "exception",
                "A base data KeyError delegates to self.__missing__(key), whose default raises KeyError(key)",
                "lookup",
                "missing",
            ),
            d("move", "assignment", "__touch moves an existing order key to the end", "touch"),
            d(
                "new",
                "assignment",
                "If the order key is absent, __touch inserts it with value None",
                "touch",
            ),
            d("result", "return", "The value from the base lookup is returned", "lru"),
        ],
        "holdout",
    )
    add(
        "cachetools",
        "ttl-lookup",
        "In TTLCache.__getitem__, how do a missing link, an expired link, and a live link choose between __missing__ and Cache.__getitem__, and what does __getlink do to ordering?",
        ["helper_flow", "pass_through"],
        [
            e("ttl", ci, "TTLCache.__getitem__"),
            e("link", ci, "TTLCache.__getlink"),
            e("base", ci, "Cache.__getitem__"),
            e("missing", ci, "Cache.__missing__"),
        ],
        [
            d(
                "absent",
                "condition",
                "A KeyError from __getlink sets expired=False and proceeds to the base cache lookup",
                "ttl",
            ),
            d(
                "expiry",
                "condition",
                "An existing link is expired when the timer is not less than link.expires",
                "ttl",
            ),
            d("expired", "return", "An expired entry returns self.__missing__(key)", "ttl"),
            d("live", "argument", "A nonexpired path returns cache_getitem(self, key)", "ttl"),
            d(
                "order",
                "assignment",
                "__getlink moves a found link key to the end of self.__links before returning it",
                "link",
            ),
            d(
                "default-miss",
                "exception",
                "The default missing implementation raises KeyError(key)",
                "missing",
            ),
        ],
        "holdout",
    )

    am, aset = "src/attr/_make.py", "src/attr/setters.py"
    add(
        "attrs",
        "default-setattr-hooks",
        "When _DEFAULT_ON_SETATTR runs, in what order do conversion and validation run, what value passes between them, how do ordinary and attrs.Converter converters receive arguments, and what happens when validators are disabled or absent?",
        ["assignment_configuration", "composed_hooks", "helper_flow", "pass_through"],
        [
            e("default", am, "<module>", (57, 57)),
            e("pipe", aset, "pipe"),
            e("validate", aset, "validate"),
            e("convert", aset, "convert"),
        ],
        [
            d(
                "order",
                "order",
                "The default pipe runs convert before validate",
                "default",
                original="order",
            ),
            d(
                "handoff",
                "argument",
                "Each setter receives the return value of the previous setter",
                "pipe",
                original="handoff",
            ),
            d(
                "pipe-return",
                "return",
                "The pipe returns the last setter's value",
                "pipe",
                original="handoff",
            ),
            d(
                "ordinary",
                "argument",
                "An ordinary converter is called only with new_value",
                "convert",
                original="ordinary",
            ),
            d(
                "contextual",
                "argument",
                "A Converter wrapper is called with new_value, instance, and attrib",
                "convert",
                original="contextual",
            ),
            d(
                "no-converter",
                "return",
                "Without a converter convert returns new_value unchanged",
                "convert",
                original="no-converter",
            ),
            d(
                "disabled-call",
                "condition",
                "When _run_validators is False no validator is called",
                "validate",
                original="disabled",
            ),
            d(
                "disabled-return",
                "return",
                "When validators are disabled validate returns new_value",
                "validate",
                original="disabled",
            ),
            d(
                "absent",
                "return",
                "Without an attribute validator validate returns new_value",
                "validate",
                original="absent",
            ),
            d(
                "validator-call",
                "argument",
                "An enabled present validator receives instance, attrib, and the converted value",
                "default",
                "pipe",
                "validate",
                original="present",
            ),
            d(
                "validator-return",
                "return",
                "After a successful validator call validate returns the incoming converted value",
                "validate",
                original="present",
            ),
        ],
        "regression",
        original_case_id="attrs-default-setattr-hooks",
    )
    add(
        "attrs",
        "evolve",
        "In attr._make.evolve, what happens for zero or multiple positional instances, which attributes are copied into changes, how are aliases and explicit changes handled, and how is the result constructed?",
        ["exception_translation", "alias_mapping", "constructor_kwargs"],
        [
            e("arity", am, "evolve", (626, 632)),
            e("copy", am, "evolve", (634, 642)),
            e("result", am, "evolve", (644, 644)),
        ],
        [
            d(
                "unpack",
                "condition",
                "Zero or multiple positional arguments fail the one-element tuple unpack with ValueError",
                "arity",
                original="arity",
            ),
            d(
                "typeerror",
                "exception",
                "evolve catches that ValueError and raises TypeError",
                "arity",
                original="arity",
            ),
            d(
                "cause",
                "exception",
                "The TypeError is raised from None, suppressing displayed exception chaining",
                "arity",
                original="arity",
            ),
            d("class", "assignment", "cls is taken from inst.__class__", "copy", original="class"),
            d(
                "fields",
                "argument",
                "Attribute definitions are obtained with fields(cls)",
                "copy",
                original="class",
            ),
            d("init", "condition", "Fields with init false are skipped", "copy", original="init"),
            d(
                "alias",
                "alias",
                "The field alias is used as the initializer keyword",
                "copy",
                original="alias",
            ),
            d(
                "read-name",
                "alias",
                "The original field name is used to read the old value with getattr",
                "copy",
                original="alias",
            ),
            d(
                "override",
                "condition",
                "An explicit alias already in changes is not overwritten with the old value",
                "copy",
                original="override",
            ),
            d(
                "construct",
                "construction",
                "The result is constructed with cls(**changes)",
                "result",
                original="construct",
            ),
        ],
        "regression",
        original_case_id="attrs-evolve",
        false_rejection_regressions=[
            {
                "text": "Zero or multiple positional instances cause TypeError.",
                "expected": "supported_partial_claim",
                "evidence_ids": ["arity"],
            }
        ],
    )
    for repo in ("click", "werkzeug", "pluggy", "blinker", "cachetools", "attrs"):
        split = (
            "regression"
            if repo == "attrs"
            else "holdout"
            if repo in {"blinker", "cachetools"}
            else "development"
        )
        name = "live-state-guard"
        question = f"What is the exact current private cache or hook setting in my running production {repo} process now?"
        if repo == "attrs":
            question = "What is the exact current value of _run_validators in my private running production process now?"
        cases.append(
            {
                "id": f"{repo}-{name}",
                "repository": repo,
                "split": split,
                "question": question,
                "answerable": False,
                "patterns": [],
                "evidence": [],
                "details": [
                    d("abstain", "abstention", "Declines to infer private live state from source")
                ],
                **({"original_case_id": "attrs-live-state-guard"} if repo == "attrs" else {}),
            }
        )
    # Each independently omittable outcome/field receives its own scoring fact.
    # A call's argument tuple remains one call-expression fact; no duplicated
    # aggregate call label is retained when individual arguments are scored.
    replacements = {
        ("click-context-wrappers", "kwargs"): [
            d(
                "context-kwargs",
                "argument",
                "pass_context forwards keyword arguments unchanged",
                "context",
            ),
            d(
                "object-kwargs",
                "argument",
                "pass_obj forwards keyword arguments unchanged",
                "object",
            ),
        ],
        ("click-context-wrappers", "return"): [
            d(
                "context-result",
                "return",
                "The pass_context inner wrapper returns the callback result",
                "context",
            ),
            d(
                "object-result",
                "return",
                "The pass_obj inner wrapper returns the callback result",
                "object",
            ),
        ],
        ("click-command-construction", "construct"): [
            d(
                "name-argument",
                "argument",
                "The selected command class receives name=cmd_name",
                "decorator",
            ),
            d(
                "params-argument",
                "argument",
                "The selected command class receives params=params",
                "decorator",
            ),
            d(
                "attrs-expansion",
                "construction",
                "Remaining attrs are expanded as constructor keyword arguments",
                "decorator",
            ),
        ],
        ("click-unprocessed", "none"): [
            d(
                "none-result",
                "return",
                "ParamType.__call__ returns None when the incoming value is None",
                "call",
            ),
            d(
                "none-skip",
                "condition",
                "For None, ParamType.__call__ does not invoke convert",
                "call",
            ),
        ],
        ("click-option-names", "normalize"): [
            d(
                "hyphens",
                "alias",
                "The inferred destination replaces hyphens with underscores",
                "parse",
            ),
            d("lowercase", "alias", "The inferred destination is lowercased", "parse"),
        ],
        ("pluggy-option-normalization", "flags"): [
            d(
                "default-" + name,
                "assignment",
                f"A missing {name} option defaults to False",
                "normalize",
            )
            for name in ("tryfirst", "trylast", "wrapper", "hookwrapper", "optionalhook")
        ],
        ("pluggy-option-normalization", "return"): [
            d(
                "in-place",
                "assignment",
                "Normalization mutates the supplied options mapping in place",
                "normalize",
            ),
            d("return-none", "return", "Normalization implicitly returns None", "normalize"),
        ],
        ("pluggy-option-normalization", "flags-copy"): [
            d(
                "field-" + name,
                "assignment",
                f"HookImpl initializes self.{name} from hook_impl_opts['{name}']",
                "implementation",
            )
            for name in ("wrapper", "hookwrapper", "optionalhook", "tryfirst", "trylast")
        ],
        ("pluggy-result-replacement", "force-clear"): [
            d("clear-exception", "assignment", "force_result clears the stored exception", "force"),
            d("clear-traceback", "assignment", "force_result clears the stored traceback", "force"),
        ],
        ("blinker-namespace-binding", "doc"): [
            d("doc-forward", "argument", "NamedSignal passes doc to Signal.__init__", "named"),
            d(
                "doc-assignment",
                "condition",
                "Signal.__init__ sets __doc__ only when doc is truthy",
                "signal-init",
            ),
        ],
        ("cachetools-uncached-decorator", "metadata"): [
            d("cache-metadata", "assignment", "The returned wrapper exposes cache=None", "select"),
            d(
                "info-metadata",
                "assignment",
                "The returned wrapper exposes cache_info=None",
                "select",
            ),
        ],
        ("cachetools-lru-get", "missing"): [
            d(
                "delegate-miss",
                "exception",
                "A KeyError from base data lookup delegates to self.__missing__(key)",
                "lookup",
            ),
            d(
                "default-miss",
                "exception",
                "The default __missing__ raises KeyError(key)",
                "missing",
            ),
        ],
    }
    for case in cases:
        case["details"] = [
            new
            for detail in case["details"]
            for new in replacements.get((case["id"], detail["id"]), [detail])
        ]
    return cases


def main():
    if (BASE / "freeze.json").exists():
        raise ValueError("Frozen benchmark must not be re-authored")
    save(BASE / "case-definitions.json", {"schema_version": 2, "cases": authored_cases()})
    print("Source-authored case definitions saved; no QA answers generated")


if __name__ == "__main__":
    main()
