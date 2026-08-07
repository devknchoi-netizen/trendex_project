apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: trendx2
  namespace: argocd
spec:
  description: TRENDX2 EKS Auto Mode WEB/WAS project

  sourceRepos:
    - "__CD_REPO_URL__"

  destinations:
    - namespace: trendx2
      server: https://kubernetes.default.svc

  clusterResourceWhitelist:
    - group: ""
      kind: Namespace
    - group: eks.amazonaws.com
      kind: IngressClassParams
    - group: networking.k8s.io
      kind: IngressClass

  namespaceResourceWhitelist:
    - group: "*"
      kind: "*"

  orphanedResources:
    warn: true
    ignore:
      - kind: Secret
        name: rds-secret
      - kind: Secret
        name: kis-secret
      - kind: ServiceAccount
        name: default
      - kind: ConfigMap
        name: kube-root-ca.crt
      - group: eks.amazonaws.com
        kind: TargetGroupBinding
