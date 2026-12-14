Python API
==========

Import these objects directly from ``myrmia``. The :doc:`python` guide explains
the data structures and :doc:`tutorials` contains executable examples.

.. currentmodule:: myrmia

Client
------

.. autoclass:: Client
   :members:

Job
---

.. autoclass:: Job
   :members:

Run
---

.. autoclass:: Run
   :members:

Document options
----------------

.. autoclass:: DocumentOptions
   :members:

Search and follow-up questions
------------------------------

See :doc:`discovery` for a worked example.

See :doc:`passage` for a comparison of article selection methods.

.. autofunction:: select_articles

.. autoclass:: PassageIndex
   :members:

.. autoclass:: Passage
   :members:

.. autoclass:: Reading
   :members:

Worker callbacks
----------------

.. autoclass:: WorkerRequest
   :members:

.. autoclass:: WorkerResult
   :members:

Local endpoints
---------------

.. py:data:: OLLAMA

   Default Ollama endpoint, ``http://127.0.0.1:11434/v1``.

.. py:data:: LM_STUDIO

   Default LM Studio endpoint, ``http://127.0.0.1:1234/v1``.

Prompt interface
----------------

.. autofunction:: ask

.. autoexception:: PromptError

Routing
-------

See :doc:`routing` for training, calibration and worked comparisons.

.. autofunction:: openjev_status

.. autofunction:: openjev_choice

.. autoclass:: Router
   :members:

.. autoclass:: Route
   :members:

.. autoclass:: Decision
   :members:

.. autoclass:: ConfidenceGate
   :members:

.. autoclass:: IntentClassifier
   :members:

.. autoclass:: DelegationPolicy
   :members:
