# Documentation: helpdesk-cloud-native

The documents of THIS project. The platform underneath (the cluster, Karpenter, the Gateway, observability, the CI,
the scripts) is explained in the template, in one place, so that it is kept up to date only there.

## This project

| Document                                     | What it answers                                                                                                                |
| -------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| [../README.md](../README.md)                 | **what** the project is, how to run it locally, and **how to run it on AWS**, step by step, with the checks                    |
| [project-notes.md](project-notes.md)         | **every step** of the project in order: the decisions with their alternatives, how each part works, the code with its comments |
| [project-questions.md](project-questions.md) | the **check questions** of every phase, with their answers ("The trap" where the first guess was wrong)                        |
| [app-history.md](app-history.md)             | how the app got from MERN to Django + React, and what changed                                                                  |

**Reading order:** the README for the big picture, then the notes phase by phase. After a phase, its questions in
`project-questions.md`: try to answer before opening an answer.

## The platform (in the template)

[eks-platform-template](https://github.com/SziNo/eks-platform-template), its `docs/` folder:

| Document                                                                                                             | What it answers                                                                 |
| -------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------- |
| [docs/README.md](https://github.com/SziNo/eks-platform-template/blob/main/docs/README.md)                            | the learning path: what to read, in which order                                 |
| [docs/guides/](https://github.com/SziNo/eks-platform-template/blob/main/docs/guides/README.md)                       | **how** the pieces fit together: the code, explained, and how to check it       |
| [docs/notes.md](https://github.com/SziNo/eks-platform-template/blob/main/docs/notes.md)                              | **why** the platform is built this way: every decision with its alternatives    |
| [docs/eks-jogosultsagok.md](https://github.com/SziNo/eks-platform-template/blob/main/docs/eks-jogosultsagok.md)      | EKS permissions in depth: IAM, RBAC and the bridges between them (in Hungarian) |
| [check questions](https://github.com/SziNo/eks-platform-template/blob/main/docs/guides/questions/check-questions.md) | the platform's check questions with their answers                               |

**"md 9.3" and the like** in the code's comments (`terraform/`, `.github/workflows/`) are chapters of
`eks-jogosultsagok.md`: that code came from the template unchanged, so its references point there.

This project changed nothing in those files: until phase H it carried a copy of them, byte for byte the same as the
template's (checked with `diff -rq` before the copies were removed).
