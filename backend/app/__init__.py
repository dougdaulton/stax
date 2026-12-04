"""Stax: household work, assigned, tracked and paid.

Layout is the one `sane init` writes: ``domain`` is the app's own logic, plain
Python (no web, no database, no Sane imports); ``adapters`` implement the ports
the domain asks for; ``api`` is a thin FastAPI layer over the domain services;
``main`` is the entrypoint.
"""

__version__ = "0.3.0"
