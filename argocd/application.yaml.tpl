apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: trendx2
  namespace: argocd
  finalizers:
    - resources-finalizer.argocd.argoproj.io
spec:
  project: trendx2

  source:
    repoURL: "__CD_REPO_URL__"
    targetRevision: feature/infra-cd
    path: k8s/overlays/dev

  destination:
    server: https://kubernetes.default.svc
    namespace: trendx2

  syncPolicy:
    automated:
      enabled: true
      prune: true
      selfHeal: true
      allowEmpty: false

    syncOptions:
      - CreateNamespace=true
      - ApplyOutOfSyncOnly=true
      - PruneLast=true
      - RespectIgnoreDifferences=true

    retry:
      limit: 5
      refresh: true
      backoff:
        duration: 10s
        factor: 2
        maxDuration: 3m

  ignoreDifferences:
    - group: apps
      kind: Deployment
      jsonPointers:
        - /spec/replicas

  revisionHistoryLimit: 10
