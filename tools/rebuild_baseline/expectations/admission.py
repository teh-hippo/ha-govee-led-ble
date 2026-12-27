"""Identities the rebuild cannot resolve yet."""

# Identities the rules cannot resolve on purpose: master decides them without a value the rebuild waits for.
NOT_READY_PINNED = {
    **{
        ("H6182", label): "The recorded identity lacks firmware or hardware required by the controller rules."
        for label in (
            "original-controller-name",
            "pact2.1",
            "pact2.1-hw1.00.00",
            "pact2.1-hw2.01.00",
            "unidentified",
        )
    },
    **{
        ("H6181", label): "the controller and scene rules require firmware and hardware before replay"
        for label in ("original-controller-name", "pact10.1", "unidentified")
    },
    **{
        ("H605C", label): "capture and brightness require firmware, absent from this pair-only record"
        for label in ("pact1.1", "pact1.2")
    },
    ("H6072", "pact1.1-fw1.03.00"): "protocol ID selects music but cannot replace hardware for the segment layout",
    ("H6159", "original-controller-name"): "the original name supplies neither controller firmware nor hardware",
    ("H6159", "pact1.1"): "setup requires firmware and hardware; this identity supplies neither",
    ("H6159", "pact2.1"): "setup requires firmware and hardware; this identity supplies neither",
    ("H6159", "unidentified"): "setup requires firmware and hardware; this identity supplies neither",
    ("H6138", "original-controller-name"): "its music selector requires firmware, absent from this name-only record",
    ("H6138", "pact1.1"): "the unlisted fallback needs versions, absent from this pair-only record",
    ("H6138", "pact10.1"): "the later music modes require versions, absent from this pair-only record",
    ("H6138", "unidentified"): "its music selector needs firmware, absent from this unidentified record",
    ("H6139", "original-controller-name"): "its rules read firmware, which this recorded identity does not supply",
    ("H6139", "pact1.1"): "its rules read firmware, which this recorded identity does not supply",
    ("H6139", "pact10.1"): "its music rule reads firmware and hardware, which this recorded identity does not supply",
    ("H6139", "unidentified"): "its rules read firmware, which an unidentified lamp has not reported",
    ("H6179", "pact10.1"): "its upload and music rules read firmware and hardware, which this record lacks",
    ("H6053", "pact1.1"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H6053", "pact1.1-fw1.00.12"): "its section rule requires hardware; this recorded identity supplies none",
    ("H6053", "pact2.1"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H6076", "pact1.1"): "its music rule reads firmware, which this recorded identity does not supply",
    ("H6076", "pact2.1"): "its music rule reads firmware, which this recorded identity does not supply",
    ("H60A1", "pact1.1"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H60A1", "pact2.1"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H60A6", "pact1.1"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H60A6", "pact1.2"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H60A6", "pact1.3"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H60A6", "pact1.4"): "setup requires firmware and hardware; this recorded identity supplies neither",
    ("H6102", "pact1.1"): "the controller requires versions absent from the record",
    ("H6102", "pact10.1"): "the controller requires versions absent from the record",
    ("H6102", "unidentified"): "neither version is recorded",
    ("H6117", "pact1.1"): "its independent rules require firmware and hardware, neither recorded here",
    ("H6117", "pact2.1"): "its independent rules require firmware and hardware, neither recorded here",
    ("H6117", "unidentified"): "its independent rules require firmware and hardware, neither recorded here",
    ("H6125", "pact1.1"): "firmware and hardware are missing",
    ("H6125", "pact10.1"): "firmware and hardware are missing",
    ("H6125", "unidentified"): "firmware and hardware are missing",
    ("H6127", "pact1.1"): "firmware and hardware are missing",
    ("H6127", "pact10.1"): "firmware and hardware are missing",
    ("H6127", "unidentified"): "firmware and hardware are missing",
}
