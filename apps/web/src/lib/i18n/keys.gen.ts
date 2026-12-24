// Sinh tự động bởi scripts/gen-i18n.mjs từ db/seed/ui_messages.json. Không sửa tay: npm run i18n:types

export const MESSAGE_KEYS = [
  "a11y.skipToContent",
  "account.changePassword",
  "account.changePasswordDesc",
  "account.currentPassword",
  "account.danger.confirmWord",
  "account.danger.deleteButton",
  "account.danger.deleteDesc",
  "account.danger.deleteTitle",
  "account.danger.exportButton",
  "account.danger.exportDesc",
  "account.danger.exportFile",
  "account.danger.exportTitle",
  "account.danger.passwordOf",
  "account.danger.preparing",
  "account.danger.title",
  "account.danger.typeToConfirm",
  "account.displayName",
  "account.emailUnverified",
  "account.emailVerified",
  "account.googleHint",
  "account.languageHint",
  "account.nameSaved",
  "account.nav.billing",
  "account.nav.documents",
  "account.nav.label",
  "account.nav.org",
  "account.nav.profile",
  "account.nav.sessions",
  "account.nav.usage",
  "account.passwordChanged",
  "account.profile",
  "account.repeat",
  "account.resendVerification",
  "account.saveChanges",
  "account.verificationResent",
  "admin.a",
  "admin.actions",
  "admin.addToEval",
  "admin.addedToEval",
  "admin.badFeedback",
  "admin.chart.byDay",
  "admin.chart.total",
  "admin.cost",
  "admin.cost30d",
  "admin.costByOrg",
  "admin.costToday",
  "admin.createdAt",
  "admin.demoData",
  "admin.demoDataHint",
  "admin.enable2fa",
  "admin.evalCandidates",
  "admin.forbidden",
  "admin.guest",
  "admin.leads",
  "admin.llmCost30",
  "admin.memo",
  "admin.need2fa",
  "admin.need2faBody",
  "admin.noAccess",
  "admin.noBadFeedback",
  "admin.noCandidates",
  "admin.noLeads",
  "admin.noResults",
  "admin.note",
  "admin.org",
  "admin.orgs",
  "admin.payingOrgs",
  "admin.planSet",
  "admin.profit",
  "admin.q",
  "admin.questions",
  "admin.questions30",
  "admin.questions30d",
  "admin.questionsToday",
  "admin.revenue",
  "admin.search",
  "admin.searchPlaceholder",
  "admin.searchUsers",
  "admin.setPlan",
  "admin.setPlan.current",
  "admin.setPlan.expires",
  "admin.setPlan.org",
  "admin.setPlan.submit",
  "admin.setPlan.title",
  "admin.teamSize",
  "admin.users",
  "adminAi.colP50",
  "adminAi.colP95",
  "adminAi.cost",
  "adminAi.costByDay",
  "adminAi.costByModel",
  "adminAi.count",
  "adminAi.days",
  "adminAi.fallbackRate",
  "adminAi.feedback",
  "adminAi.latency",
  "adminAi.lowest",
  "adminAi.model",
  "adminAi.noTraces",
  "adminAi.p95",
  "adminAi.problems",
  "adminAi.questions",
  "adminAi.sampledNote",
  "adminAi.stage",
  "adminAi.stageLatency",
  "adminAi.status",
  "adminAi.statusMix",
  "adminAi.subtitle",
  "adminAi.thumbsDown",
  "adminAi.time",
  "adminAi.title",
  "adminAi.topScore",
  "adminAi.trace.answer",
  "adminAi.trace.contentGone",
  "adminAi.trace.question",
  "adminAi.trace.retrieved",
  "adminAi.trace.sampleReason",
  "adminAi.trace.title",
  "adminAi.trace.traceId",
  "adminAi.trace.verification",
  "adminAi.ttft",
  "adminAi.verifyFail",
  "adminAi.view",
  "adminGraph.approve",
  "adminGraph.approved",
  "adminGraph.approvedMsg",
  "adminGraph.confidence",
  "adminGraph.empty",
  "adminGraph.evidence",
  "adminGraph.intro",
  "adminGraph.pending",
  "adminGraph.reject",
  "adminGraph.rejected",
  "adminGraph.rejectedMsg",
  "adminGraph.relation",
  "adminGraph.search",
  "adminGraph.source",
  "adminGraph.target",
  "adminGraph.title",
  "adminGraph.total",
  "adminI18n.back",
  "adminI18n.counts",
  "adminI18n.edit",
  "adminI18n.edited",
  "adminI18n.filter.all",
  "adminI18n.filter.changed",
  "adminI18n.filter.missing",
  "adminI18n.filter.untranslated",
  "adminI18n.filterLabel",
  "adminI18n.help",
  "adminI18n.key",
  "adminI18n.missing",
  "adminI18n.reset",
  "adminI18n.search",
  "adminI18n.title",
  "adminI18n.tokensMismatch",
  "adminPay.allStatuses",
  "adminPay.customer",
  "adminPay.filter",
  "adminPay.invoiceRetried",
  "adminPay.refund",
  "adminPay.refundAmount",
  "adminPay.refundHint",
  "adminPay.refundReason",
  "adminPay.refundRef",
  "adminPay.refundSaved",
  "adminPay.refundSubmit",
  "adminPay.refundTitle",
  "adminPay.retryInvoice",
  "adminPay.revokePlan",
  "adminPay.search",
  "adminPay.title",
  "adminPay.totals",
  "apiKeys.confirmRevoke",
  "apiKeys.copy",
  "apiKeys.create",
  "apiKeys.createButton",
  "apiKeys.empty",
  "apiKeys.existing",
  "apiKeys.hide",
  "apiKeys.meta",
  "apiKeys.name",
  "apiKeys.namePlaceholder",
  "apiKeys.neverUsed",
  "apiKeys.planNotice",
  "apiKeys.seeBusiness",
  "apiKeys.showOnce",
  "apiKeys.sub",
  "auth.backToLogin",
  "auth.callback.failed",
  "auth.callback.finishing",
  "auth.callback.title",
  "auth.email",
  "auth.forgot.sent",
  "auth.forgot.submit",
  "auth.forgot.subtitle",
  "auth.forgot.title",
  "auth.google",
  "auth.loadingSession",
  "auth.password",
  "billing.col.amount",
  "billing.col.date",
  "billing.col.invoice",
  "billing.col.method",
  "billing.continuePay",
  "billing.grace",
  "billing.history",
  "billing.historyEmpty",
  "billing.invoiceDownload",
  "billing.invoiceFailed",
  "billing.invoicePending",
  "billing.lookupCode",
  "billing.manage",
  "billing.mock.back",
  "billing.mock.badge",
  "billing.mock.body",
  "billing.mock.submit",
  "billing.mock.title",
  "billing.order.canceled",
  "billing.order.expired",
  "billing.order.failed",
  "billing.order.paid",
  "billing.order.pending",
  "billing.order.refunded",
  "billing.periodEnd",
  "billing.prepaidNote",
  "billing.profileDesc",
  "billing.profileSaved",
  "billing.profileTitle",
  "billing.provider",
  "billing.providerName.manual",
  "billing.providerName.mock",
  "billing.refunded",
  "billing.renew",
  "billing.status.active",
  "billing.status.canceled",
  "billing.status.incomplete",
  "billing.status.none",
  "billing.status.past_due",
  "billing.status.trialing",
  "billing.status.unpaid",
  "billing.statusLabel",
  "billing.success",
  "brand.name",
  "buyer.address",
  "buyer.companyName",
  "buyer.email",
  "buyer.emailInvalid",
  "buyer.name",
  "buyer.personalHint",
  "buyer.required",
  "buyer.taxCode",
  "buyer.taxCodeInvalid",
  "buyer.type",
  "buyer.typeCompany",
  "buyer.typePersonal",
  "chat.answerError",
  "chat.asOf",
  "chat.closeSidebar",
  "chat.copyAnswer",
  "chat.copyLink",
  "chat.details",
  "chat.disableShare",
  "chat.editQuestion",
  "chat.emptyBody",
  "chat.emptyTitle",
  "chat.exportDocx",
  "chat.exportPdf",
  "chat.feedbackLabel",
  "chat.feedbackPlaceholder",
  "chat.followUps",
  "chat.helpful",
  "chat.helpfulShort",
  "chat.interrupted",
  "chat.langHint",
  "chat.langHintSwitch",
  "chat.loading",
  "chat.metaTitle",
  "chat.newConversation",
  "chat.noData",
  "chat.notFound",
  "chat.notHelpful",
  "chat.notHelpfulShort",
  "chat.openHistory",
  "chat.phase.searching",
  "chat.phase.thinking",
  "chat.phase.writing",
  "chat.quotaOut",
  "chat.quotaReset",
  "chat.regenerate",
  "chat.regenerateShort",
  "chat.resend",
  "chat.sendFeedback",
  "chat.share",
  "chat.shareCopied",
  "chat.shareDisabled",
  "chat.shareInfo",
  "chat.shareTitle",
  "chat.showRelatedSources",
  "chat.showSources",
  "chat.sidebar",
  "chat.sources",
  "chat.startNew",
  "chat.starter1",
  "chat.starter2",
  "chat.starter3",
  "chat.starter4",
  "chat.status.llmUnavailable",
  "chat.status.noBasis",
  "chat.status.outOfScope",
  "chat.status.partial",
  "chat.status.refused",
  "chat.status.regenerated",
  "chat.status.retrievalOnly",
  "chat.stopped",
  "chat.thanks",
  "chat.tooFast",
  "chat.understood",
  "chat.viewSource",
  "chat.watching",
  "checkoutPage.cardHint",
  "checkoutPage.invoiceHint",
  "checkoutPage.invoiceToggle",
  "checkoutPage.method.card",
  "checkoutPage.method.cardDesc",
  "checkoutPage.method.payos",
  "checkoutPage.method.payosDesc",
  "checkoutPage.method.unavailable",
  "checkoutPage.method.vnpay",
  "checkoutPage.method.vnpayDesc",
  "checkoutPage.methodTitle",
  "checkoutPage.pay",
  "checkoutPage.perMonth",
  "checkoutPage.period.1",
  "checkoutPage.period.12",
  "checkoutPage.period.3",
  "checkoutPage.periodHint",
  "checkoutPage.periodTitle",
  "checkoutPage.prepaidNote",
  "checkoutPage.sandbox",
  "checkoutPage.save",
  "checkoutPage.summary",
  "checkoutPage.title",
  "checkoutPage.total",
  "checkoutPage.vatExempt",
  "checkoutPage.vatIncluded",
  "common.back",
  "common.cancel",
  "common.close",
  "common.copied",
  "common.copy",
  "common.delete",
  "common.deleting",
  "common.disclaimerShort",
  "common.done",
  "common.language",
  "common.loading",
  "common.no",
  "common.noData",
  "common.opening",
  "common.or",
  "common.plan",
  "common.processing",
  "common.retry",
  "common.save",
  "common.saving",
  "common.seePlans",
  "common.sending",
  "common.unlimited",
  "common.yes",
  "composer.asOfLabel",
  "composer.clearDate",
  "composer.dateButton",
  "composer.dateTitle",
  "composer.inputLabel",
  "composer.notice",
  "composer.placeholder",
  "composer.send",
  "composer.stop",
  "documents.approve",
  "documents.approveConfirm",
  "documents.badType",
  "documents.choose",
  "documents.confirmDelete",
  "documents.delete",
  "documents.drop",
  "documents.empty",
  "documents.injectionWarning",
  "documents.inputLabel",
  "documents.meta",
  "documents.pendingNote",
  "documents.planNotice",
  "documents.quota",
  "documents.reject",
  "documents.rejectedNote",
  "documents.reviewed",
  "documents.status.pending",
  "documents.status.rejected",
  "documents.sub",
  "documents.supported",
  "documents.tooLarge",
  "documents.upload",
  "documents.uploaded",
  "documents.uploading",
  "documents.yours",
  "einvoice.buyer",
  "einvoice.itemName",
  "einvoice.lookupCode",
  "einvoice.mockTitle",
  "einvoice.number",
  "einvoice.total",
  "einvoice.unit",
  "email.friend",
  "email.invite.body",
  "email.invite.subject",
  "email.invoice.body",
  "email.invoice.subject",
  "email.lead.body",
  "email.lead.subject",
  "email.renewal.body",
  "email.renewal.expiredBody",
  "email.renewal.expiredSubject",
  "email.renewal.subject",
  "email.reset.body",
  "email.reset.subject",
  "email.verify.body",
  "email.verify.subject",
  "email.watch.body",
  "email.watch.subject",
  "err.accountGone",
  "err.admin2faRequired",
  "err.adminOnly",
  "err.answerFailed",
  "err.answerNotFound",
  "err.apiKeyInvalid",
  "err.apiKeyMissing",
  "err.apiKeyNoChatScope",
  "err.apiKeyNotFound",
  "err.apiKeyPublicOnly",
  "err.billingStripeActive",
  "err.billingUnavailable",
  "err.buyerFieldRequired",
  "err.conversationNotFound",
  "err.currentPasswordWrong",
  "err.documentNotFound",
  "err.edgeNotFound",
  "err.emailInvalid",
  "err.emailTaken",
  "err.emailUnverifiedFeature",
  "err.ephemeralConversationFull",
  "err.ephemeralConversationLimit",
  "err.expiryInPast",
  "err.fileNoText",
  "err.fileTooLarge",
  "err.fileTypeUnsupported",
  "err.fileUnreadable",
  "err.forbidden",
  "err.googleNotConfigured",
  "err.guestClaimed",
  "err.guestClaimedOther",
  "err.guestDisabled",
  "err.guestQuotaExceeded",
  "err.guestTokenInvalid",
  "err.guestUnavailable",
  "err.i18nEmpty",
  "err.i18nKeyNotFound",
  "err.i18nPlaceholders",
  "err.internal",
  "err.invalidCredentials",
  "err.inviteInvalid",
  "err.inviteOtherEmail",
  "err.leadRateLimited",
  "err.llmBudgetExhausted",
  "err.localeNotFound",
  "err.loginLocked",
  "err.loginRequired",
  "err.memberNotFound",
  "err.methodNotAllowed",
  "err.noBillingInfo",
  "err.notFound",
  "err.nothingToRegenerate",
  "err.orderNotFound",
  "err.orgNotFound",
  "err.ownerNotRemovable",
  "err.ownerRoleLocked",
  "err.passwordSameAsEmail",
  "err.passwordTooLong",
  "err.passwordTooShort",
  "err.passwordTooSimple",
  "err.passwordWrong",
  "err.paymentGatewayError",
  "err.paymentMethodUnavailable",
  "err.paymentSignatureInvalid",
  "err.periodInvalid",
  "err.planApiKeys",
  "err.planExport",
  "err.planInvalid",
  "err.planMembers",
  "err.planNotPurchasable",
  "err.planPrivateDocs",
  "err.planPrivateDocsLimit",
  "err.planPublicApi",
  "err.planRequired",
  "err.planWatches",
  "err.provisionNotFound",
  "err.questionEmpty",
  "err.questionNotFound",
  "err.questionTooLong",
  "err.quotaExceeded",
  "err.rateLimited",
  "err.refundNotPaid",
  "err.refundTooLarge",
  "err.registerChallengeFailed",
  "err.registerDomainLimited",
  "err.resendWait",
  "err.resetLinkInvalid",
  "err.sessionExpired",
  "err.sessionNotFound",
  "err.sessionRevoked",
  "err.shareDisabled",
  "err.shareNotFound",
  "err.taxCodeInvalid",
  "err.tooManyStreams",
  "err.totpAlreadyEnabled",
  "err.totpInvalid",
  "err.totpInvalidOrUsed",
  "err.totpRequired",
  "err.traceNotFound",
  "err.unauthorized",
  "err.validation",
  "err.verifyLinkInvalid",
  "error.code.email_not_verified",
  "error.code.email_taken",
  "error.code.forbidden",
  "error.code.internal_error",
  "error.code.invalid_credentials",
  "error.code.invalid_token",
  "error.code.invalid_totp",
  "error.code.not_found",
  "error.code.payload_too_large",
  "error.code.plan_required",
  "error.code.quota_exceeded",
  "error.code.rate_limited",
  "error.code.totp_required",
  "error.code.unauthorized",
  "error.code.validation_error",
  "error.code.weak_password",
  "error.generic",
  "error.network",
  "error.withDetail",
  "error.withStatus",
  "export.answer",
  "export.docTitle",
  "export.exportedAt",
  "export.filename",
  "export.heading",
  "export.myDataFilename",
  "export.question",
  "export.relatedSources",
  "export.sources",
  "faq.a1",
  "faq.a2",
  "faq.a3",
  "faq.a4",
  "faq.a5",
  "faq.a6",
  "faq.a7",
  "faq.q1",
  "faq.q2",
  "faq.q3",
  "faq.q4",
  "faq.q5",
  "faq.q6",
  "faq.q7",
  "footer.copyright",
  "footer.navLabel",
  "footer.privacy",
  "footer.security",
  "footer.status",
  "footer.terms",
  "guest.bannerLabel",
  "guest.emptyBody",
  "guest.emptyTitle",
  "guest.expired",
  "guest.keepHint",
  "guest.login",
  "guest.metaTitle",
  "guest.out",
  "guest.outSignup",
  "guest.preparing",
  "guest.remaining",
  "guest.restart",
  "guest.retry",
  "guest.signup",
  "guest.starter2",
  "guest.title",
  "guest.tryCta",
  "guest.trying",
  "invite.doneBody",
  "invite.doneTitle",
  "invite.invalid",
  "invite.join",
  "invite.joining",
  "invite.signedInAs",
  "invite.subtitle",
  "invite.theOrg",
  "invite.title",
  "invite.viewMembers",
  "landing.ask.examples",
  "landing.ask.hint",
  "landing.ask.label",
  "landing.ask.placeholder",
  "landing.ask.submit",
  "landing.aud.answer",
  "landing.aud.employee.a",
  "landing.aud.employee.src",
  "landing.aud.hr.a",
  "landing.aud.hr.src",
  "landing.aud.legal.a",
  "landing.aud.legal.src",
  "landing.aud.more",
  "landing.aud.question",
  "landing.aud.sources",
  "landing.aud.tax.a",
  "landing.aud.tax.src",
  "landing.beta",
  "landing.betaNote",
  "landing.coverage.lead",
  "landing.coverage.notYetBody",
  "landing.coverage.note",
  "landing.coverage.suggest",
  "landing.coverage.title",
  "landing.ctaBody",
  "landing.ctaTitle",
  "landing.disclaimer",
  "landing.example.caption",
  "landing.faq.data.a",
  "landing.faq.data.q",
  "landing.faq.more",
  "landing.feature.cite.chip",
  "landing.feature.cite.path",
  "landing.feature.cite.pathLabel",
  "landing.feature.refuse.answer",
  "landing.feature.refuse.note",
  "landing.feature.refuse.question",
  "landing.feature.validity.applies",
  "landing.feature.validity.from",
  "landing.feature.validity.notApplies",
  "landing.feature.validity.question",
  "landing.feature.validity.range",
  "landing.feature.validity.v1",
  "landing.feature.validity.v2",
  "landing.features.title",
  "landing.headline",
  "landing.hero.answer",
  "landing.hero.answerLabel",
  "landing.hero.cite",
  "landing.hero.citedLabel",
  "landing.hero.demoLabel",
  "landing.hero.fullText",
  "landing.hero.inForce",
  "landing.hero.lessText",
  "landing.hero.notice",
  "landing.hero.official",
  "landing.hero.provenance",
  "landing.hero.question",
  "landing.hero.questionLabel",
  "landing.hero.src1.sub",
  "landing.hero.src1.title",
  "landing.hero.src2.sub",
  "landing.hero.src2.title",
  "landing.hero.verbatim",
  "landing.lead",
  "landing.og.tagline",
  "landing.persona.employee.body",
  "landing.persona.employee.q1",
  "landing.persona.employee.q2",
  "landing.persona.employee.q3",
  "landing.persona.employee.title",
  "landing.persona.hr.body",
  "landing.persona.hr.q1",
  "landing.persona.hr.q2",
  "landing.persona.hr.q3",
  "landing.persona.hr.title",
  "landing.persona.legal.body",
  "landing.persona.legal.q1",
  "landing.persona.legal.q2",
  "landing.persona.legal.q3",
  "landing.persona.legal.title",
  "landing.persona.tax.body",
  "landing.persona.tax.q1",
  "landing.persona.tax.q2",
  "landing.persona.tax.q3",
  "landing.persona.tax.title",
  "landing.personas.lead",
  "landing.personas.title",
  "landing.pricing.lead",
  "landing.pricing.title",
  "landing.privacy.pii.body",
  "landing.privacy.pii.title",
  "landing.privacy.retention.body",
  "landing.privacy.retention.title",
  "landing.privacy.tenant.body",
  "landing.privacy.tenant.title",
  "landing.privacy.tracking.body",
  "landing.privacy.tracking.title",
  "landing.privacy.training.body",
  "landing.privacy.training.title",
  "landing.scope.civil",
  "landing.scope.civil.texts",
  "landing.scope.col.corpus",
  "landing.scope.col.field",
  "landing.scope.col.status",
  "landing.scope.col.texts",
  "landing.scope.consumer",
  "landing.scope.consumer.texts",
  "landing.scope.counts",
  "landing.scope.criminal",
  "landing.scope.criminal.texts",
  "landing.scope.data",
  "landing.scope.data.texts",
  "landing.scope.enterprise",
  "landing.scope.enterprise.texts",
  "landing.scope.insurance",
  "landing.scope.insurance.texts",
  "landing.scope.labour",
  "landing.scope.labour.texts",
  "landing.scope.land",
  "landing.scope.land.texts",
  "landing.scope.none",
  "landing.scope.status.covered",
  "landing.scope.status.notYet",
  "landing.scope.status.partial",
  "landing.scope.tax",
  "landing.scope.tax.texts",
  "landing.scope.traffic",
  "landing.scope.traffic.texts",
  "landing.seePricing",
  "landing.stats.articles",
  "landing.stats.clauses",
  "landing.stats.documents",
  "landing.stats.label",
  "landing.stats.updated",
  "landing.suggest.body",
  "landing.suggest.prefill",
  "landing.suggest.title",
  "landing.trust.cite.body",
  "landing.trust.cite.title",
  "landing.trust.injection.body",
  "landing.trust.injection.title",
  "landing.trust.refuse.body",
  "landing.trust.refuse.title",
  "landing.trust.validity.body",
  "landing.trust.validity.title",
  "landing.trust.verify.body",
  "landing.trust.verify.title",
  "legal.draftNotice",
  "login.forgot",
  "login.noAccount",
  "login.registerFree",
  "login.submitting",
  "login.subtitle",
  "login.title",
  "login.tooMany",
  "login.totpInfo",
  "login.totpLabel",
  "meta.description",
  "meta.title",
  "meta.titleTemplate",
  "nav.account",
  "nav.admin",
  "nav.closeMenu",
  "nav.faq",
  "nav.howItWorks",
  "nav.login",
  "nav.logout",
  "nav.mainLabel",
  "nav.mobileLabel",
  "nav.openChat",
  "nav.openMenu",
  "nav.pricing",
  "nav.tryFree",
  "offline.body",
  "offline.title",
  "org.confirmRemove",
  "org.copyInvite",
  "org.invite",
  "org.inviteCreated",
  "org.inviteDesc",
  "org.name",
  "org.planNotice",
  "org.remove",
  "org.role",
  "org.role.admin",
  "org.role.member",
  "org.role.owner",
  "org.roleOf",
  "org.sendInvite",
  "org.sub",
  "password.min8",
  "password.mismatch",
  "password.new",
  "password.newRepeat",
  "payqr.cancel",
  "payqr.expiredSoon",
  "payqr.instructions",
  "payqr.months",
  "payqr.openGateway",
  "payqr.orderCode",
  "payqr.qrAlt",
  "payqr.simulate",
  "payqr.title",
  "payqr.waiting",
  "plan.business.name",
  "plan.business.tagline",
  "plan.free.name",
  "plan.free.tagline",
  "plan.pro.name",
  "plan.pro.tagline",
  "plan.row.apiKeys",
  "plan.row.export",
  "plan.row.fallbackModel",
  "plan.row.history",
  "plan.row.members",
  "plan.row.privateDocs",
  "plan.row.questionsPerDay",
  "plan.row.rate",
  "plan.row.watch",
  "plan.value.days",
  "plan.value.documents",
  "plan.value.forever",
  "plan.value.oneUser",
  "plan.value.perMinute",
  "plan.value.unlimitedUsers",
  "plan.value.users",
  "pricing.benefit",
  "pricing.compare",
  "pricing.contact",
  "pricing.contactBody",
  "pricing.contactSales",
  "pricing.contactTitle",
  "pricing.current",
  "pricing.fallback",
  "pricing.footnote",
  "pricing.perMonth",
  "pricing.redirecting",
  "pricing.subtitle",
  "pricing.title",
  "pricing.upgradeTo",
  "pricing.useFree",
  "privacy.metaTitle",
  "privacy.s1.i1",
  "privacy.s1.i2",
  "privacy.s1.i3",
  "privacy.s1.title",
  "privacy.s2.i1",
  "privacy.s2.i2",
  "privacy.s2.i3",
  "privacy.s2.title",
  "privacy.s3.p",
  "privacy.s3.title",
  "privacy.s4.i1",
  "privacy.s4.i2",
  "privacy.s4.i3",
  "privacy.s4.title",
  "privacy.s5.p",
  "privacy.s5.title",
  "privacy.s6.p",
  "privacy.s6.title",
  "quota.exhausted",
  "quota.upgrade",
  "quota.used",
  "register.agree",
  "register.haveAccount",
  "register.name",
  "register.pwHint",
  "register.submit",
  "register.submitting",
  "register.subtitle",
  "register.title",
  "reset.done",
  "reset.invalid",
  "reset.resend",
  "reset.subtitle",
  "reset.title",
  "result.failedBody",
  "result.failedTitle",
  "result.invoiceNote",
  "result.metaTitle",
  "result.missing",
  "result.paidBody",
  "result.paidTitle",
  "result.pendingBody",
  "result.pendingLong",
  "result.pendingTitle",
  "result.startChat",
  "result.tryAgain",
  "result.viewBilling",
  "sales.company",
  "sales.email",
  "sales.message",
  "sales.name",
  "sales.sentBody",
  "sales.sentTitle",
  "sales.submit",
  "sales.teamSize",
  "security.answers",
  "security.data",
  "security.lead",
  "security.title",
  "sessions.active",
  "sessions.browser",
  "sessions.browserOn",
  "sessions.confirmAll",
  "sessions.meta",
  "sessions.revoke",
  "sessions.revokeAll",
  "sessions.sub",
  "sessions.thisDevice",
  "sessions.unknownDevice",
  "share.badge",
  "share.ctaBody",
  "share.ctaTitle",
  "share.metaTitle",
  "share.notFound",
  "share.untitled",
  "sidebar.confirmDelete",
  "sidebar.delete",
  "sidebar.empty",
  "sidebar.history",
  "sidebar.recent",
  "sidebar.rename",
  "sidebar.renameLabel",
  "sidebar.saveName",
  "sidebar.untitled",
  "sources.amendments.amended",
  "sources.amendments.effective",
  "sources.amendments.empty",
  "sources.amendments.error",
  "sources.amendments.loading",
  "sources.amendments.repealed",
  "sources.amendments.replaced",
  "sources.amendments.title",
  "sources.cardLabel",
  "sources.citedGroup",
  "sources.close",
  "sources.collapse",
  "sources.empty",
  "sources.expand",
  "sources.moreActions",
  "sources.noFullText",
  "sources.ocrBadge",
  "sources.ocrHint",
  "sources.openOriginal",
  "sources.relatedGroup",
  "sources.title",
  "sources.watch",
  "status.allOk",
  "status.api",
  "status.apiDesc",
  "status.checkedAt",
  "status.checking",
  "status.degraded",
  "status.error",
  "status.ready",
  "status.readyDesc",
  "status.recheck",
  "status.subtitle",
  "status.unreachable",
  "status.up",
  "status.web",
  "status.webDesc",
  "terms.metaTitle",
  "terms.s1.p",
  "terms.s1.title",
  "terms.s2.p",
  "terms.s2.title",
  "terms.s3.i1",
  "terms.s3.i2",
  "terms.s3.title",
  "terms.s4.i1",
  "terms.s4.i2",
  "terms.s4.title",
  "terms.s5.p",
  "terms.s5.title",
  "terms.s6.p",
  "terms.s6.title",
  "terms.s7.p",
  "terms.s7.title",
  "twofa.confirmCode",
  "twofa.copySecret",
  "twofa.desc",
  "twofa.disable",
  "twofa.enable",
  "twofa.on",
  "twofa.qrAlt",
  "twofa.qrLoading",
  "twofa.setup",
  "twofa.step1",
  "twofa.step2",
  "twofa.step3",
  "twofa.title",
  "twofa.turnOff",
  "twofa.turnedOff",
  "twofa.turnedOn",
  "upgrade.feature.export",
  "upgrade.feature.members",
  "upgrade.feature.privateDocs",
  "upgrade.feature.questions",
  "upgrade.feature.watch",
  "upgrade.featureIn",
  "upgrade.generic",
  "upgrade.later",
  "upgrade.title",
  "usage.cost",
  "usage.currentPlan",
  "usage.entitlements",
  "usage.questionsToday",
  "usage.rate",
  "usage.today",
  "usage.unlimited",
  "usage.upgrade",
  "usage.watch",
  "validity.amended",
  "validity.expired",
  "validity.unknown",
  "validity.valid",
  "validity.validUntil",
  "verify.expired",
  "verify.invalid",
  "verify.loading",
  "verify.ok",
  "verify.resendHint",
  "verify.startChat",
  "verify.title",
  "watches.changed",
  "watches.empty",
  "watches.listDesc",
  "watches.listTitle",
  "watches.planNotice",
  "watches.since",
  "watches.sub",
  "watches.title",
  "watches.unwatch",
] as const;

export type MessageKey = (typeof MESSAGE_KEYS)[number];

/** Tham số {tên} của từng key (null = không có tham số). */
export type MessageParams = {
  "a11y.skipToContent": null;
  "account.changePassword": null;
  "account.changePasswordDesc": null;
  "account.currentPassword": null;
  "account.danger.confirmWord": null;
  "account.danger.deleteButton": null;
  "account.danger.deleteDesc": null;
  "account.danger.deleteTitle": null;
  "account.danger.exportButton": null;
  "account.danger.exportDesc": null;
  "account.danger.exportFile": null;
  "account.danger.exportTitle": null;
  "account.danger.passwordOf": { email: string | number };
  "account.danger.preparing": null;
  "account.danger.title": null;
  "account.danger.typeToConfirm": { word: string | number };
  "account.displayName": null;
  "account.emailUnverified": null;
  "account.emailVerified": { email: string | number };
  "account.googleHint": null;
  "account.languageHint": null;
  "account.nameSaved": null;
  "account.nav.billing": null;
  "account.nav.documents": null;
  "account.nav.label": null;
  "account.nav.org": null;
  "account.nav.profile": null;
  "account.nav.sessions": null;
  "account.nav.usage": null;
  "account.passwordChanged": null;
  "account.profile": null;
  "account.repeat": null;
  "account.resendVerification": null;
  "account.saveChanges": null;
  "account.verificationResent": null;
  "admin.a": { text: string | number };
  "admin.actions": null;
  "admin.addToEval": null;
  "admin.addedToEval": null;
  "admin.badFeedback": null;
  "admin.chart.byDay": { label: string | number };
  "admin.chart.total": { value: string | number };
  "admin.cost": null;
  "admin.cost30d": null;
  "admin.costByOrg": null;
  "admin.costToday": null;
  "admin.createdAt": null;
  "admin.demoData": null;
  "admin.demoDataHint": null;
  "admin.enable2fa": null;
  "admin.evalCandidates": null;
  "admin.forbidden": null;
  "admin.guest": null;
  "admin.leads": null;
  "admin.llmCost30": null;
  "admin.memo": { text: string | number };
  "admin.need2fa": null;
  "admin.need2faBody": null;
  "admin.noAccess": null;
  "admin.noBadFeedback": null;
  "admin.noCandidates": null;
  "admin.noLeads": null;
  "admin.noResults": null;
  "admin.note": { text: string | number };
  "admin.org": null;
  "admin.orgs": null;
  "admin.payingOrgs": null;
  "admin.planSet": { org: string | number; plan: string | number };
  "admin.profit": null;
  "admin.q": { text: string | number };
  "admin.questions": null;
  "admin.questions30": null;
  "admin.questions30d": null;
  "admin.questionsToday": null;
  "admin.revenue": null;
  "admin.search": null;
  "admin.searchPlaceholder": null;
  "admin.searchUsers": null;
  "admin.setPlan": null;
  "admin.setPlan.current": { plan: string | number };
  "admin.setPlan.expires": null;
  "admin.setPlan.org": null;
  "admin.setPlan.submit": null;
  "admin.setPlan.title": null;
  "admin.teamSize": { n: string | number };
  "admin.users": null;
  "adminAi.colP50": null;
  "adminAi.colP95": null;
  "adminAi.cost": null;
  "adminAi.costByDay": null;
  "adminAi.costByModel": null;
  "adminAi.count": null;
  "adminAi.days": { n: string | number };
  "adminAi.fallbackRate": null;
  "adminAi.feedback": null;
  "adminAi.latency": null;
  "adminAi.lowest": null;
  "adminAi.model": null;
  "adminAi.noTraces": null;
  "adminAi.p95": null;
  "adminAi.problems": null;
  "adminAi.questions": null;
  "adminAi.sampledNote": null;
  "adminAi.stage": null;
  "adminAi.stageLatency": null;
  "adminAi.status": null;
  "adminAi.statusMix": null;
  "adminAi.subtitle": null;
  "adminAi.thumbsDown": null;
  "adminAi.time": null;
  "adminAi.title": null;
  "adminAi.topScore": null;
  "adminAi.trace.answer": null;
  "adminAi.trace.contentGone": null;
  "adminAi.trace.question": null;
  "adminAi.trace.retrieved": null;
  "adminAi.trace.sampleReason": null;
  "adminAi.trace.title": null;
  "adminAi.trace.traceId": null;
  "adminAi.trace.verification": null;
  "adminAi.ttft": null;
  "adminAi.verifyFail": null;
  "adminAi.view": null;
  "adminGraph.approve": null;
  "adminGraph.approved": null;
  "adminGraph.approvedMsg": null;
  "adminGraph.confidence": { value: string | number };
  "adminGraph.empty": null;
  "adminGraph.evidence": null;
  "adminGraph.intro": null;
  "adminGraph.pending": null;
  "adminGraph.reject": null;
  "adminGraph.rejected": null;
  "adminGraph.rejectedMsg": null;
  "adminGraph.relation": null;
  "adminGraph.search": null;
  "adminGraph.source": null;
  "adminGraph.target": null;
  "adminGraph.title": null;
  "adminGraph.total": { n: string | number };
  "adminI18n.back": null;
  "adminI18n.counts": { missing: string | number; total: string | number };
  "adminI18n.edit": { key: string | number; locale: string | number };
  "adminI18n.edited": null;
  "adminI18n.filter.all": null;
  "adminI18n.filter.changed": null;
  "adminI18n.filter.missing": null;
  "adminI18n.filter.untranslated": null;
  "adminI18n.filterLabel": null;
  "adminI18n.help": null;
  "adminI18n.key": null;
  "adminI18n.missing": null;
  "adminI18n.reset": null;
  "adminI18n.search": null;
  "adminI18n.title": null;
  "adminI18n.tokensMismatch": { expected: string | number };
  "adminPay.allStatuses": null;
  "adminPay.customer": null;
  "adminPay.filter": null;
  "adminPay.invoiceRetried": { code: string | number };
  "adminPay.refund": null;
  "adminPay.refundAmount": null;
  "adminPay.refundHint": null;
  "adminPay.refundReason": null;
  "adminPay.refundRef": null;
  "adminPay.refundSaved": { code: string | number };
  "adminPay.refundSubmit": null;
  "adminPay.refundTitle": null;
  "adminPay.retryInvoice": null;
  "adminPay.revokePlan": null;
  "adminPay.search": null;
  "adminPay.title": null;
  "adminPay.totals": { paid: string | number; refunded: string | number };
  "apiKeys.confirmRevoke": { name: string | number };
  "apiKeys.copy": null;
  "apiKeys.create": null;
  "apiKeys.createButton": null;
  "apiKeys.empty": null;
  "apiKeys.existing": null;
  "apiKeys.hide": null;
  "apiKeys.meta": { created: string | number; used: string | number };
  "apiKeys.name": null;
  "apiKeys.namePlaceholder": null;
  "apiKeys.neverUsed": null;
  "apiKeys.planNotice": null;
  "apiKeys.seeBusiness": null;
  "apiKeys.showOnce": { name: string | number };
  "apiKeys.sub": null;
  "auth.backToLogin": null;
  "auth.callback.failed": null;
  "auth.callback.finishing": null;
  "auth.callback.title": null;
  "auth.email": null;
  "auth.forgot.sent": null;
  "auth.forgot.submit": null;
  "auth.forgot.subtitle": null;
  "auth.forgot.title": null;
  "auth.google": null;
  "auth.loadingSession": null;
  "auth.password": null;
  "billing.col.amount": null;
  "billing.col.date": null;
  "billing.col.invoice": null;
  "billing.col.method": null;
  "billing.continuePay": null;
  "billing.grace": { date: string | number };
  "billing.history": null;
  "billing.historyEmpty": null;
  "billing.invoiceDownload": { number: string | number };
  "billing.invoiceFailed": null;
  "billing.invoicePending": null;
  "billing.lookupCode": { code: string | number };
  "billing.manage": null;
  "billing.mock.back": null;
  "billing.mock.badge": null;
  "billing.mock.body": null;
  "billing.mock.submit": null;
  "billing.mock.title": null;
  "billing.order.canceled": null;
  "billing.order.expired": null;
  "billing.order.failed": null;
  "billing.order.paid": null;
  "billing.order.pending": null;
  "billing.order.refunded": null;
  "billing.periodEnd": null;
  "billing.prepaidNote": null;
  "billing.profileDesc": null;
  "billing.profileSaved": null;
  "billing.profileTitle": null;
  "billing.provider": null;
  "billing.providerName.manual": null;
  "billing.providerName.mock": null;
  "billing.refunded": { amount: string | number };
  "billing.renew": null;
  "billing.status.active": null;
  "billing.status.canceled": null;
  "billing.status.incomplete": null;
  "billing.status.none": null;
  "billing.status.past_due": null;
  "billing.status.trialing": null;
  "billing.status.unpaid": null;
  "billing.statusLabel": null;
  "billing.success": null;
  "brand.name": null;
  "buyer.address": null;
  "buyer.companyName": null;
  "buyer.email": null;
  "buyer.emailInvalid": null;
  "buyer.name": null;
  "buyer.personalHint": null;
  "buyer.required": null;
  "buyer.taxCode": null;
  "buyer.taxCodeInvalid": null;
  "buyer.type": null;
  "buyer.typeCompany": null;
  "buyer.typePersonal": null;
  "chat.answerError": null;
  "chat.asOf": { date: string | number };
  "chat.closeSidebar": null;
  "chat.copyAnswer": null;
  "chat.copyLink": null;
  "chat.details": null;
  "chat.disableShare": null;
  "chat.editQuestion": null;
  "chat.emptyBody": null;
  "chat.emptyTitle": null;
  "chat.exportDocx": null;
  "chat.exportPdf": null;
  "chat.feedbackLabel": null;
  "chat.feedbackPlaceholder": null;
  "chat.followUps": null;
  "chat.helpful": null;
  "chat.helpfulShort": null;
  "chat.interrupted": null;
  "chat.langHint": null;
  "chat.langHintSwitch": null;
  "chat.loading": null;
  "chat.metaTitle": null;
  "chat.newConversation": null;
  "chat.noData": null;
  "chat.notFound": null;
  "chat.notHelpful": null;
  "chat.notHelpfulShort": null;
  "chat.openHistory": null;
  "chat.phase.searching": null;
  "chat.phase.thinking": null;
  "chat.phase.writing": null;
  "chat.quotaOut": null;
  "chat.quotaReset": { time: string | number };
  "chat.regenerate": null;
  "chat.regenerateShort": null;
  "chat.resend": null;
  "chat.sendFeedback": null;
  "chat.share": null;
  "chat.shareCopied": null;
  "chat.shareDisabled": null;
  "chat.shareInfo": null;
  "chat.shareTitle": null;
  "chat.showRelatedSources": { count: string | number };
  "chat.showSources": { count: string | number };
  "chat.sidebar": null;
  "chat.sources": null;
  "chat.startNew": null;
  "chat.starter1": null;
  "chat.starter2": null;
  "chat.starter3": null;
  "chat.starter4": null;
  "chat.status.llmUnavailable": null;
  "chat.status.noBasis": null;
  "chat.status.outOfScope": null;
  "chat.status.partial": null;
  "chat.status.refused": null;
  "chat.status.regenerated": null;
  "chat.status.retrievalOnly": null;
  "chat.stopped": null;
  "chat.thanks": null;
  "chat.tooFast": { seconds: string | number };
  "chat.understood": null;
  "chat.viewSource": { n: string | number };
  "chat.watching": { citation: string | number };
  "checkoutPage.cardHint": null;
  "checkoutPage.invoiceHint": null;
  "checkoutPage.invoiceToggle": null;
  "checkoutPage.method.card": null;
  "checkoutPage.method.cardDesc": null;
  "checkoutPage.method.payos": null;
  "checkoutPage.method.payosDesc": null;
  "checkoutPage.method.unavailable": null;
  "checkoutPage.method.vnpay": null;
  "checkoutPage.method.vnpayDesc": null;
  "checkoutPage.methodTitle": null;
  "checkoutPage.pay": null;
  "checkoutPage.perMonth": { price: string | number };
  "checkoutPage.period.1": null;
  "checkoutPage.period.12": null;
  "checkoutPage.period.3": null;
  "checkoutPage.periodHint": null;
  "checkoutPage.periodTitle": null;
  "checkoutPage.prepaidNote": null;
  "checkoutPage.sandbox": null;
  "checkoutPage.save": { pct: string | number };
  "checkoutPage.summary": null;
  "checkoutPage.title": null;
  "checkoutPage.total": null;
  "checkoutPage.vatExempt": null;
  "checkoutPage.vatIncluded": { rate: string | number };
  "common.back": null;
  "common.cancel": null;
  "common.close": null;
  "common.copied": null;
  "common.copy": null;
  "common.delete": null;
  "common.deleting": null;
  "common.disclaimerShort": null;
  "common.done": null;
  "common.language": null;
  "common.loading": null;
  "common.no": null;
  "common.noData": null;
  "common.opening": null;
  "common.or": null;
  "common.plan": null;
  "common.processing": null;
  "common.retry": null;
  "common.save": null;
  "common.saving": null;
  "common.seePlans": null;
  "common.sending": null;
  "common.unlimited": null;
  "common.yes": null;
  "composer.asOfLabel": null;
  "composer.clearDate": null;
  "composer.dateButton": null;
  "composer.dateTitle": null;
  "composer.inputLabel": null;
  "composer.notice": null;
  "composer.placeholder": null;
  "composer.send": null;
  "composer.stop": null;
  "documents.approve": null;
  "documents.approveConfirm": null;
  "documents.badType": { name: string | number; types: string | number };
  "documents.choose": null;
  "documents.confirmDelete": null;
  "documents.delete": { title: string | number };
  "documents.drop": null;
  "documents.empty": null;
  "documents.injectionWarning": { count: string | number };
  "documents.inputLabel": null;
  "documents.meta": { chunks: string | number; date: string | number };
  "documents.pendingNote": null;
  "documents.planNotice": null;
  "documents.quota": { count: string | number; limit: string | number };
  "documents.reject": null;
  "documents.rejectedNote": null;
  "documents.reviewed": { title: string | number };
  "documents.status.pending": null;
  "documents.status.rejected": null;
  "documents.sub": null;
  "documents.supported": null;
  "documents.tooLarge": { name: string | number };
  "documents.upload": null;
  "documents.uploaded": { chunks: string | number; title: string | number };
  "documents.uploading": { name: string | number };
  "documents.yours": null;
  "einvoice.buyer": null;
  "einvoice.itemName": { months: string | number; plan: string | number };
  "einvoice.lookupCode": null;
  "einvoice.mockTitle": null;
  "einvoice.number": null;
  "einvoice.total": null;
  "einvoice.unit": null;
  "email.friend": null;
  "email.invite.body": { link: string | number; org: string | number };
  "email.invite.subject": { org: string | number };
  "email.invoice.body": { amount: string | number; link: string | number; lookup: string | number; number: string | number };
  "email.invoice.subject": { number: string | number };
  "email.lead.body": { company: string | number; email: string | number; lang: string | number; link: string | number; message: string | number; name: string | number; team_size: string | number };
  "email.lead.subject": { company: string | number };
  "email.renewal.body": { date: string | number; link: string | number; plan: string | number };
  "email.renewal.expiredBody": { date: string | number; grace: string | number; link: string | number; plan: string | number };
  "email.renewal.expiredSubject": { plan: string | number };
  "email.renewal.subject": { days: string | number; plan: string | number };
  "email.reset.body": { link: string | number };
  "email.reset.subject": null;
  "email.verify.body": { link: string | number; name: string | number };
  "email.verify.subject": null;
  "email.watch.body": { items: string | number; link: string | number };
  "email.watch.subject": null;
  "err.accountGone": null;
  "err.admin2faRequired": null;
  "err.adminOnly": null;
  "err.answerFailed": null;
  "err.answerNotFound": null;
  "err.apiKeyInvalid": null;
  "err.apiKeyMissing": null;
  "err.apiKeyNoChatScope": null;
  "err.apiKeyNotFound": null;
  "err.apiKeyPublicOnly": null;
  "err.billingStripeActive": null;
  "err.billingUnavailable": null;
  "err.buyerFieldRequired": null;
  "err.conversationNotFound": null;
  "err.currentPasswordWrong": null;
  "err.documentNotFound": null;
  "err.edgeNotFound": null;
  "err.emailInvalid": null;
  "err.emailTaken": null;
  "err.emailUnverifiedFeature": null;
  "err.ephemeralConversationFull": null;
  "err.ephemeralConversationLimit": { max: string | number };
  "err.expiryInPast": null;
  "err.fileNoText": null;
  "err.fileTooLarge": { mb: string | number };
  "err.fileTypeUnsupported": null;
  "err.fileUnreadable": null;
  "err.forbidden": null;
  "err.googleNotConfigured": null;
  "err.guestClaimed": null;
  "err.guestClaimedOther": null;
  "err.guestDisabled": null;
  "err.guestQuotaExceeded": { limit: string | number };
  "err.guestTokenInvalid": null;
  "err.guestUnavailable": null;
  "err.i18nEmpty": null;
  "err.i18nKeyNotFound": null;
  "err.i18nPlaceholders": { expected: string | number };
  "err.internal": null;
  "err.invalidCredentials": null;
  "err.inviteInvalid": null;
  "err.inviteOtherEmail": null;
  "err.leadRateLimited": null;
  "err.llmBudgetExhausted": null;
  "err.localeNotFound": null;
  "err.loginLocked": { minutes: string | number };
  "err.loginRequired": null;
  "err.memberNotFound": null;
  "err.methodNotAllowed": null;
  "err.noBillingInfo": null;
  "err.notFound": null;
  "err.nothingToRegenerate": null;
  "err.orderNotFound": null;
  "err.orgNotFound": null;
  "err.ownerNotRemovable": null;
  "err.ownerRoleLocked": null;
  "err.passwordSameAsEmail": null;
  "err.passwordTooLong": null;
  "err.passwordTooShort": { min: string | number };
  "err.passwordTooSimple": null;
  "err.passwordWrong": null;
  "err.paymentGatewayError": null;
  "err.paymentMethodUnavailable": null;
  "err.paymentSignatureInvalid": null;
  "err.periodInvalid": null;
  "err.planApiKeys": null;
  "err.planExport": null;
  "err.planInvalid": null;
  "err.planMembers": null;
  "err.planNotPurchasable": null;
  "err.planPrivateDocs": null;
  "err.planPrivateDocsLimit": { max: string | number };
  "err.planPublicApi": null;
  "err.planRequired": null;
  "err.planWatches": null;
  "err.provisionNotFound": null;
  "err.questionEmpty": null;
  "err.questionNotFound": null;
  "err.questionTooLong": { max: string | number };
  "err.quotaExceeded": { limit: string | number };
  "err.rateLimited": { seconds: string | number };
  "err.refundNotPaid": null;
  "err.refundTooLarge": null;
  "err.registerChallengeFailed": null;
  "err.registerDomainLimited": { seconds: string | number };
  "err.resendWait": null;
  "err.resetLinkInvalid": null;
  "err.sessionExpired": null;
  "err.sessionNotFound": null;
  "err.sessionRevoked": null;
  "err.shareDisabled": null;
  "err.shareNotFound": null;
  "err.taxCodeInvalid": null;
  "err.tooManyStreams": null;
  "err.totpAlreadyEnabled": null;
  "err.totpInvalid": null;
  "err.totpInvalidOrUsed": null;
  "err.totpRequired": null;
  "err.traceNotFound": null;
  "err.unauthorized": null;
  "err.validation": null;
  "err.verifyLinkInvalid": null;
  "error.code.email_not_verified": null;
  "error.code.email_taken": null;
  "error.code.forbidden": null;
  "error.code.internal_error": null;
  "error.code.invalid_credentials": null;
  "error.code.invalid_token": null;
  "error.code.invalid_totp": null;
  "error.code.not_found": null;
  "error.code.payload_too_large": null;
  "error.code.plan_required": null;
  "error.code.quota_exceeded": null;
  "error.code.rate_limited": null;
  "error.code.totp_required": null;
  "error.code.unauthorized": null;
  "error.code.validation_error": null;
  "error.code.weak_password": null;
  "error.generic": null;
  "error.network": null;
  "error.withDetail": { detail: string | number };
  "error.withStatus": { status: string | number };
  "export.answer": null;
  "export.docTitle": null;
  "export.exportedAt": { time: string | number };
  "export.filename": null;
  "export.heading": null;
  "export.myDataFilename": null;
  "export.question": null;
  "export.relatedSources": null;
  "export.sources": null;
  "faq.a1": null;
  "faq.a2": null;
  "faq.a3": null;
  "faq.a4": null;
  "faq.a5": null;
  "faq.a6": null;
  "faq.a7": null;
  "faq.q1": null;
  "faq.q2": null;
  "faq.q3": null;
  "faq.q4": null;
  "faq.q5": null;
  "faq.q6": null;
  "faq.q7": null;
  "footer.copyright": { year: string | number };
  "footer.navLabel": null;
  "footer.privacy": null;
  "footer.security": null;
  "footer.status": null;
  "footer.terms": null;
  "guest.bannerLabel": null;
  "guest.emptyBody": null;
  "guest.emptyTitle": null;
  "guest.expired": null;
  "guest.keepHint": null;
  "guest.login": null;
  "guest.metaTitle": null;
  "guest.out": null;
  "guest.outSignup": null;
  "guest.preparing": null;
  "guest.remaining": { limit: string | number; remaining: string | number };
  "guest.restart": null;
  "guest.retry": null;
  "guest.signup": null;
  "guest.starter2": null;
  "guest.title": null;
  "guest.tryCta": null;
  "guest.trying": null;
  "invite.doneBody": { org: string | number };
  "invite.doneTitle": null;
  "invite.invalid": null;
  "invite.join": null;
  "invite.joining": null;
  "invite.signedInAs": { email: string | number };
  "invite.subtitle": null;
  "invite.theOrg": null;
  "invite.title": null;
  "invite.viewMembers": null;
  "landing.ask.examples": null;
  "landing.ask.hint": null;
  "landing.ask.label": null;
  "landing.ask.placeholder": null;
  "landing.ask.submit": null;
  "landing.aud.answer": null;
  "landing.aud.employee.a": null;
  "landing.aud.employee.src": null;
  "landing.aud.hr.a": null;
  "landing.aud.hr.src": null;
  "landing.aud.legal.a": null;
  "landing.aud.legal.src": null;
  "landing.aud.more": null;
  "landing.aud.question": null;
  "landing.aud.sources": null;
  "landing.aud.tax.a": null;
  "landing.aud.tax.src": null;
  "landing.beta": null;
  "landing.betaNote": null;
  "landing.coverage.lead": null;
  "landing.coverage.notYetBody": null;
  "landing.coverage.note": null;
  "landing.coverage.suggest": null;
  "landing.coverage.title": null;
  "landing.ctaBody": null;
  "landing.ctaTitle": null;
  "landing.disclaimer": null;
  "landing.example.caption": { date: string | number };
  "landing.faq.data.a": null;
  "landing.faq.data.q": null;
  "landing.faq.more": null;
  "landing.feature.cite.chip": null;
  "landing.feature.cite.path": null;
  "landing.feature.cite.pathLabel": null;
  "landing.feature.refuse.answer": null;
  "landing.feature.refuse.note": null;
  "landing.feature.refuse.question": null;
  "landing.feature.validity.applies": null;
  "landing.feature.validity.from": { from: string | number };
  "landing.feature.validity.notApplies": null;
  "landing.feature.validity.question": null;
  "landing.feature.validity.range": { from: string | number; to: string | number };
  "landing.feature.validity.v1": null;
  "landing.feature.validity.v2": null;
  "landing.features.title": null;
  "landing.headline": null;
  "landing.hero.answer": null;
  "landing.hero.answerLabel": null;
  "landing.hero.cite": { n: string | number; title: string | number };
  "landing.hero.citedLabel": null;
  "landing.hero.demoLabel": null;
  "landing.hero.fullText": { n: string | number };
  "landing.hero.inForce": { date: string | number };
  "landing.hero.lessText": null;
  "landing.hero.notice": null;
  "landing.hero.official": null;
  "landing.hero.provenance": { date: string | number };
  "landing.hero.question": null;
  "landing.hero.questionLabel": null;
  "landing.hero.src1.sub": null;
  "landing.hero.src1.title": null;
  "landing.hero.src2.sub": null;
  "landing.hero.src2.title": null;
  "landing.hero.verbatim": null;
  "landing.lead": null;
  "landing.og.tagline": null;
  "landing.persona.employee.body": null;
  "landing.persona.employee.q1": null;
  "landing.persona.employee.q2": null;
  "landing.persona.employee.q3": null;
  "landing.persona.employee.title": null;
  "landing.persona.hr.body": null;
  "landing.persona.hr.q1": null;
  "landing.persona.hr.q2": null;
  "landing.persona.hr.q3": null;
  "landing.persona.hr.title": null;
  "landing.persona.legal.body": null;
  "landing.persona.legal.q1": null;
  "landing.persona.legal.q2": null;
  "landing.persona.legal.q3": null;
  "landing.persona.legal.title": null;
  "landing.persona.tax.body": null;
  "landing.persona.tax.q1": null;
  "landing.persona.tax.q2": null;
  "landing.persona.tax.q3": null;
  "landing.persona.tax.title": null;
  "landing.personas.lead": null;
  "landing.personas.title": null;
  "landing.pricing.lead": null;
  "landing.pricing.title": null;
  "landing.privacy.pii.body": null;
  "landing.privacy.pii.title": null;
  "landing.privacy.retention.body": null;
  "landing.privacy.retention.title": null;
  "landing.privacy.tenant.body": null;
  "landing.privacy.tenant.title": null;
  "landing.privacy.tracking.body": null;
  "landing.privacy.tracking.title": null;
  "landing.privacy.training.body": null;
  "landing.privacy.training.title": null;
  "landing.scope.civil": null;
  "landing.scope.civil.texts": null;
  "landing.scope.col.corpus": null;
  "landing.scope.col.field": null;
  "landing.scope.col.status": null;
  "landing.scope.col.texts": null;
  "landing.scope.consumer": null;
  "landing.scope.consumer.texts": null;
  "landing.scope.counts": { articles: string | number; documents: string | number };
  "landing.scope.criminal": null;
  "landing.scope.criminal.texts": null;
  "landing.scope.data": null;
  "landing.scope.data.texts": null;
  "landing.scope.enterprise": null;
  "landing.scope.enterprise.texts": null;
  "landing.scope.insurance": null;
  "landing.scope.insurance.texts": null;
  "landing.scope.labour": null;
  "landing.scope.labour.texts": null;
  "landing.scope.land": null;
  "landing.scope.land.texts": null;
  "landing.scope.none": null;
  "landing.scope.status.covered": null;
  "landing.scope.status.notYet": null;
  "landing.scope.status.partial": null;
  "landing.scope.tax": null;
  "landing.scope.tax.texts": null;
  "landing.scope.traffic": null;
  "landing.scope.traffic.texts": null;
  "landing.seePricing": null;
  "landing.stats.articles": null;
  "landing.stats.clauses": null;
  "landing.stats.documents": null;
  "landing.stats.label": null;
  "landing.stats.updated": null;
  "landing.suggest.body": null;
  "landing.suggest.prefill": null;
  "landing.suggest.title": null;
  "landing.trust.cite.body": null;
  "landing.trust.cite.title": null;
  "landing.trust.injection.body": null;
  "landing.trust.injection.title": null;
  "landing.trust.refuse.body": null;
  "landing.trust.refuse.title": null;
  "landing.trust.validity.body": null;
  "landing.trust.validity.title": null;
  "landing.trust.verify.body": null;
  "landing.trust.verify.title": null;
  "legal.draftNotice": null;
  "login.forgot": null;
  "login.noAccount": null;
  "login.registerFree": null;
  "login.submitting": null;
  "login.subtitle": null;
  "login.title": null;
  "login.tooMany": { seconds: string | number };
  "login.totpInfo": null;
  "login.totpLabel": null;
  "meta.description": null;
  "meta.title": null;
  "meta.titleTemplate": null;
  "nav.account": null;
  "nav.admin": null;
  "nav.closeMenu": null;
  "nav.faq": null;
  "nav.howItWorks": null;
  "nav.login": null;
  "nav.logout": null;
  "nav.mainLabel": null;
  "nav.mobileLabel": null;
  "nav.openChat": null;
  "nav.openMenu": null;
  "nav.pricing": null;
  "nav.tryFree": null;
  "offline.body": null;
  "offline.title": null;
  "org.confirmRemove": { email: string | number };
  "org.copyInvite": null;
  "org.invite": null;
  "org.inviteCreated": null;
  "org.inviteDesc": null;
  "org.name": null;
  "org.planNotice": null;
  "org.remove": { email: string | number };
  "org.role": null;
  "org.role.admin": null;
  "org.role.member": null;
  "org.role.owner": null;
  "org.roleOf": { email: string | number };
  "org.sendInvite": null;
  "org.sub": { max: string | number; org: string | number };
  "password.min8": null;
  "password.mismatch": null;
  "password.new": null;
  "password.newRepeat": null;
  "payqr.cancel": null;
  "payqr.expiredSoon": null;
  "payqr.instructions": null;
  "payqr.months": { n: string | number };
  "payqr.openGateway": null;
  "payqr.orderCode": null;
  "payqr.qrAlt": null;
  "payqr.simulate": null;
  "payqr.title": null;
  "payqr.waiting": { time: string | number };
  "plan.business.name": null;
  "plan.business.tagline": null;
  "plan.free.name": null;
  "plan.free.tagline": null;
  "plan.pro.name": null;
  "plan.pro.tagline": null;
  "plan.row.apiKeys": null;
  "plan.row.export": null;
  "plan.row.fallbackModel": null;
  "plan.row.history": null;
  "plan.row.members": null;
  "plan.row.privateDocs": null;
  "plan.row.questionsPerDay": null;
  "plan.row.rate": null;
  "plan.row.watch": null;
  "plan.value.days": { n: string | number };
  "plan.value.documents": { n: string | number };
  "plan.value.forever": null;
  "plan.value.oneUser": null;
  "plan.value.perMinute": { n: string | number };
  "plan.value.unlimitedUsers": null;
  "plan.value.users": { n: string | number };
  "pricing.benefit": null;
  "pricing.compare": null;
  "pricing.contact": null;
  "pricing.contactBody": null;
  "pricing.contactSales": null;
  "pricing.contactTitle": null;
  "pricing.current": null;
  "pricing.fallback": null;
  "pricing.footnote": null;
  "pricing.perMonth": null;
  "pricing.redirecting": null;
  "pricing.subtitle": null;
  "pricing.title": null;
  "pricing.upgradeTo": { plan: string | number };
  "pricing.useFree": null;
  "privacy.metaTitle": null;
  "privacy.s1.i1": null;
  "privacy.s1.i2": null;
  "privacy.s1.i3": null;
  "privacy.s1.title": null;
  "privacy.s2.i1": null;
  "privacy.s2.i2": null;
  "privacy.s2.i3": null;
  "privacy.s2.title": null;
  "privacy.s3.p": null;
  "privacy.s3.title": null;
  "privacy.s4.i1": null;
  "privacy.s4.i2": null;
  "privacy.s4.i3": null;
  "privacy.s4.title": null;
  "privacy.s5.p": null;
  "privacy.s5.title": null;
  "privacy.s6.p": null;
  "privacy.s6.title": null;
  "quota.exhausted": { limit: string | number };
  "quota.upgrade": null;
  "quota.used": { limit: string | number; used: string | number };
  "register.agree": null;
  "register.haveAccount": null;
  "register.name": null;
  "register.pwHint": null;
  "register.submit": null;
  "register.submitting": null;
  "register.subtitle": null;
  "register.title": null;
  "reset.done": null;
  "reset.invalid": null;
  "reset.resend": null;
  "reset.subtitle": null;
  "reset.title": null;
  "result.failedBody": null;
  "result.failedTitle": null;
  "result.invoiceNote": null;
  "result.metaTitle": null;
  "result.missing": null;
  "result.paidBody": { date: string | number; plan: string | number };
  "result.paidTitle": null;
  "result.pendingBody": null;
  "result.pendingLong": null;
  "result.pendingTitle": null;
  "result.startChat": null;
  "result.tryAgain": null;
  "result.viewBilling": null;
  "sales.company": null;
  "sales.email": null;
  "sales.message": null;
  "sales.name": null;
  "sales.sentBody": null;
  "sales.sentTitle": null;
  "sales.submit": null;
  "sales.teamSize": null;
  "security.answers": null;
  "security.data": null;
  "security.lead": null;
  "security.title": null;
  "sessions.active": null;
  "sessions.browser": null;
  "sessions.browserOn": { browser: string | number; os: string | number };
  "sessions.confirmAll": null;
  "sessions.meta": { active: string | number; created: string | number; ip: string | number };
  "sessions.revoke": null;
  "sessions.revokeAll": null;
  "sessions.sub": null;
  "sessions.thisDevice": null;
  "sessions.unknownDevice": null;
  "share.badge": null;
  "share.ctaBody": null;
  "share.ctaTitle": null;
  "share.metaTitle": null;
  "share.notFound": null;
  "share.untitled": null;
  "sidebar.confirmDelete": { title: string | number };
  "sidebar.delete": { title: string | number };
  "sidebar.empty": null;
  "sidebar.history": null;
  "sidebar.recent": null;
  "sidebar.rename": { title: string | number };
  "sidebar.renameLabel": null;
  "sidebar.saveName": null;
  "sidebar.untitled": null;
  "sources.amendments.amended": null;
  "sources.amendments.effective": { date: string | number };
  "sources.amendments.empty": null;
  "sources.amendments.error": null;
  "sources.amendments.loading": null;
  "sources.amendments.repealed": null;
  "sources.amendments.replaced": null;
  "sources.amendments.title": null;
  "sources.cardLabel": { citation: string | number; n: string | number };
  "sources.citedGroup": { count: string | number };
  "sources.close": null;
  "sources.collapse": null;
  "sources.empty": null;
  "sources.expand": null;
  "sources.moreActions": null;
  "sources.noFullText": null;
  "sources.ocrBadge": null;
  "sources.ocrHint": null;
  "sources.openOriginal": null;
  "sources.relatedGroup": { count: string | number };
  "sources.title": null;
  "sources.watch": null;
  "status.allOk": null;
  "status.api": null;
  "status.apiDesc": null;
  "status.checkedAt": { time: string | number };
  "status.checking": null;
  "status.degraded": null;
  "status.error": { status: string | number };
  "status.ready": null;
  "status.readyDesc": null;
  "status.recheck": null;
  "status.subtitle": null;
  "status.unreachable": null;
  "status.up": null;
  "status.web": null;
  "status.webDesc": null;
  "terms.metaTitle": null;
  "terms.s1.p": null;
  "terms.s1.title": null;
  "terms.s2.p": null;
  "terms.s2.title": null;
  "terms.s3.i1": null;
  "terms.s3.i2": null;
  "terms.s3.title": null;
  "terms.s4.i1": null;
  "terms.s4.i2": null;
  "terms.s4.title": null;
  "terms.s5.p": null;
  "terms.s5.title": null;
  "terms.s6.p": null;
  "terms.s6.title": null;
  "terms.s7.p": null;
  "terms.s7.title": null;
  "twofa.confirmCode": null;
  "twofa.copySecret": null;
  "twofa.desc": null;
  "twofa.disable": null;
  "twofa.enable": null;
  "twofa.on": null;
  "twofa.qrAlt": null;
  "twofa.qrLoading": null;
  "twofa.setup": null;
  "twofa.step1": null;
  "twofa.step2": null;
  "twofa.step3": null;
  "twofa.title": null;
  "twofa.turnOff": null;
  "twofa.turnedOff": null;
  "twofa.turnedOn": null;
  "upgrade.feature.export": null;
  "upgrade.feature.members": null;
  "upgrade.feature.privateDocs": null;
  "upgrade.feature.questions": null;
  "upgrade.feature.watch": null;
  "upgrade.featureIn": { feature: string | number };
  "upgrade.generic": null;
  "upgrade.later": null;
  "upgrade.title": null;
  "usage.cost": { cost: string | number };
  "usage.currentPlan": { plan: string | number };
  "usage.entitlements": null;
  "usage.questionsToday": null;
  "usage.rate": { n: string | number };
  "usage.today": null;
  "usage.unlimited": null;
  "usage.upgrade": null;
  "usage.watch": null;
  "validity.amended": null;
  "validity.expired": null;
  "validity.unknown": null;
  "validity.valid": null;
  "validity.validUntil": null;
  "verify.expired": null;
  "verify.invalid": null;
  "verify.loading": null;
  "verify.ok": null;
  "verify.resendHint": null;
  "verify.startChat": null;
  "verify.title": null;
  "watches.changed": null;
  "watches.empty": null;
  "watches.listDesc": null;
  "watches.listTitle": null;
  "watches.planNotice": null;
  "watches.since": { date: string | number };
  "watches.sub": null;
  "watches.title": null;
  "watches.unwatch": { citation: string | number };
};
