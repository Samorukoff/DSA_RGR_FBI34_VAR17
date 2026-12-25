from app.errors import TransitionNotAllowed, check_role, require

ACTION_FIELDS = {
    "review": {"originality", "ai_content", "topic_matches", "revision_required"},
    "resubmit": {"new_content"},
    "text_check": {"proofreading_result"},
    "legal_check": {"legal_result"},
}


def criteria_met(article):
    return (
        article.review_completed
        and article.originality >= 85
        and article.ai_content == 0
        and article.topic_matches
    )


def checks_completed(article):
    return article.proofreading_result is not None and article.legal_result is not None


def correctable_remarks(article):
    return (
        checks_completed(article)
        and article.legal_result != "rejected"
        and (article.proofreading_result == "revision" or article.legal_result == "revision")
    )


ACTION_ROLES = {
    "review": "editor",
    "reject_by_criteria": "system",
    "return_for_revision": "system",
    "reject_limit": "system",
    "send_for_check": "system",
    "recall": "author",
    "resubmit": "author",
    "expire_revision": "system",
    "text_check": "proofreader",
    "legal_check": "lawyer",
    "reject_legal": "system",
    "send_for_approval": "system",
    "approve": "editor",
    "reject": "editor",
    "publish": "system",
}


class ArticleState:
    name = ""
    allowed = frozenset()

    def review(self, article, data):
        raise TransitionNotAllowed(self.name, "review")

    def reject_by_criteria(self, article, data):
        raise TransitionNotAllowed(self.name, "reject_by_criteria")

    def return_for_revision(self, article, data):
        raise TransitionNotAllowed(self.name, "return_for_revision")

    def reject_limit(self, article, data):
        raise TransitionNotAllowed(self.name, "reject_limit")

    def send_for_check(self, article, data):
        raise TransitionNotAllowed(self.name, "send_for_check")

    def recall(self, article, data):
        raise TransitionNotAllowed(self.name, "recall")

    def resubmit(self, article, data):
        raise TransitionNotAllowed(self.name, "resubmit")

    def expire_revision(self, article, data):
        raise TransitionNotAllowed(self.name, "expire_revision")

    def text_check(self, article, data):
        raise TransitionNotAllowed(self.name, "text_check")

    def legal_check(self, article, data):
        raise TransitionNotAllowed(self.name, "legal_check")

    def reject_legal(self, article, data):
        raise TransitionNotAllowed(self.name, "reject_legal")

    def send_for_approval(self, article, data):
        raise TransitionNotAllowed(self.name, "send_for_approval")

    def approve(self, article, data):
        raise TransitionNotAllowed(self.name, "approve")

    def reject(self, article, data):
        raise TransitionNotAllowed(self.name, "reject")

    def publish(self, article, data):
        raise TransitionNotAllowed(self.name, "publish")


class UnderReview(ArticleState):
    name = "under_review"
    allowed = frozenset({
        "review",
        "reject_by_criteria",
        "return_for_revision",
        "reject_limit",
        "send_for_check",
        "recall",
    })

    def review(self, article, data):
        require(not article.review_completed, "Эта версия уже рассмотрена")
        if data.revision_required:
            require(data.comment, "Укажите замечания редактора")
        return UnderReview()

    def reject_by_criteria(self, article, data):
        require(article.review_completed, "Редактор не завершил рассмотрение")
        require(not criteria_met(article), "Критерии допуска выполнены")
        return Rejected()

    def return_for_revision(self, article, data):
        require(criteria_met(article), "Критерии допуска не подтверждены")
        require(article.revision_required, "Замечаний редактора нет")
        require(article.revision_count < 3, "Лимит возвратов исчерпан")
        return ReturnedForRevision()

    def reject_limit(self, article, data):
        require(criteria_met(article), "Критерии допуска не подтверждены")
        require(article.revision_required, "Замечаний редактора нет")
        require(article.revision_count >= 3, "Лимит возвратов ещё не исчерпан")
        return Rejected()

    def send_for_check(self, article, data):
        require(criteria_met(article), "Критерии допуска не подтверждены")
        require(not article.revision_required, "Есть замечания редактора")
        return Checking()

    def recall(self, article, data):
        return RecalledByAuthor()


class ReturnedForRevision(ArticleState):
    name = "returned_for_revision"
    allowed = frozenset({
        "resubmit",
        "expire_revision",
        "recall",
    })

    def resubmit(self, article, data):
        return UnderReview()

    def expire_revision(self, article, data):
        return Expired()

    def recall(self, article, data):
        return RecalledByAuthor()


class Checking(ArticleState):
    name = "checking"
    allowed = frozenset({
        "text_check",
        "legal_check",
        "reject_legal",
        "return_for_revision",
        "reject_limit",
        "send_for_approval",
        "recall",
    })

    def text_check(self, article, data):
        require(article.proofreading_result is None, "Корректура уже выполнена")
        if data.proofreading_result == "revision":
            require(data.comment, "Укажите замечания корректора")
        return Checking()

    def legal_check(self, article, data):
        require(article.legal_result is None, "Юридическая проверка уже выполнена")
        if data.legal_result != "approved":
            require(data.comment, "Укажите юридические нарушения")
        return Checking()

    def reject_legal(self, article, data):
        require(checks_completed(article), "Нужно завершить обе проверки")
        require(article.legal_result == "rejected", "Нет неустранимых нарушений")
        return Rejected()

    def return_for_revision(self, article, data):
        require(correctable_remarks(article),
                "Нужны обе проверки и только устранимые замечания")
        require(article.revision_count < 3, "Лимит возвратов исчерпан")
        return ReturnedForRevision()

    def reject_limit(self, article, data):
        require(correctable_remarks(article),
                "Нужны обе проверки и только устранимые замечания")
        require(article.revision_count >= 3, "Лимит возвратов ещё не исчерпан")
        return Rejected()

    def send_for_approval(self, article, data):
        require(article.proofreading_result == "approved" and article.legal_result == "approved",
                "Обе проверки должны завершиться без замечаний")
        return AwaitingApproval()

    def recall(self, article, data):
        return RecalledByAuthor()


class AwaitingApproval(ArticleState):
    name = "awaiting_approval"
    allowed = frozenset({
        "approve",
        "reject",
        "recall",
    })

    def approve(self, article, data):
        return Approved()

    def reject(self, article, data):
        require(data.comment, "Укажите причину отказа")
        return Rejected()

    def recall(self, article, data):
        return RecalledByAuthor()


class Approved(ArticleState):
    name = "approved"
    allowed = frozenset({
        "publish",
    })

    def publish(self, article, data):
        return Published()


class Published(ArticleState):
    name = "published"


class Rejected(ArticleState):
    name = "rejected"


class Expired(ArticleState):
    name = "expired"


class RecalledByAuthor(ArticleState):
    name = "recalled_by_author"


STATES = {
    state.name: state for state in (
        UnderReview, ReturnedForRevision, Checking, AwaitingApproval, Approved,
        Published, Rejected, Expired, RecalledByAuthor,
    )
}


class Article:
    def __init__(self, row):
        self._state = STATES[row.status]()
        self.content = row.content
        self.version = row.version
        self.review_completed = row.review_completed
        self.originality = row.originality
        self.ai_content = row.ai_content
        self.topic_matches = row.topic_matches
        self.revision_required = row.revision_required
        self.revision_count = row.revision_count
        self.proofreading_result = row.proofreading_result
        self.legal_result = row.legal_result

    @property
    def status(self):
        return self._state.name

    @property
    def allowed_events(self):
        return self._state.allowed

    def actions_for(self, role):
        return [key for key, owner in ACTION_ROLES.items()
                if key in self.allowed_events and owner == role]

    def review(self, data):
        self._state = self._state.review(self, data)
        self.originality = data.originality
        self.ai_content = data.ai_content
        self.topic_matches = data.topic_matches
        self.revision_required = data.revision_required
        self.review_completed = True
        return {
            "originality": self.originality,
            "ai_content": self.ai_content,
            "topic_matches": self.topic_matches,
            "revision_required": self.revision_required,
            "review_completed": self.review_completed,
        }

    def reject_by_criteria(self, data):
        self._state = self._state.reject_by_criteria(self, data)

    def return_for_revision(self, data):
        self._state = self._state.return_for_revision(self, data)
        self.revision_count += 1
        return {"revision_count": self.revision_count}

    def reject_limit(self, data):
        self._state = self._state.reject_limit(self, data)

    def send_for_check(self, data):
        self._state = self._state.send_for_check(self, data)

    def recall(self, data):
        self._state = self._state.recall(self, data)

    def resubmit(self, data):
        self._state = self._state.resubmit(self, data)
        self.content = data.new_content
        self.version += 1
        self.review_completed = False
        self.originality = None
        self.ai_content = None
        self.topic_matches = None
        self.revision_required = None
        self.proofreading_result = None
        self.legal_result = None
        return {
            "content": self.content,
            "version": self.version,
            "review_completed": self.review_completed,
            "originality": self.originality,
            "ai_content": self.ai_content,
            "topic_matches": self.topic_matches,
            "revision_required": self.revision_required,
            "proofreading_result": self.proofreading_result,
            "legal_result": self.legal_result,
        }

    def expire_revision(self, data):
        self._state = self._state.expire_revision(self, data)

    def text_check(self, data):
        self._state = self._state.text_check(self, data)
        self.proofreading_result = data.proofreading_result
        return {"proofreading_result": self.proofreading_result}

    def legal_check(self, data):
        self._state = self._state.legal_check(self, data)
        self.legal_result = data.legal_result
        return {"legal_result": self.legal_result}

    def reject_legal(self, data):
        self._state = self._state.reject_legal(self, data)

    def send_for_approval(self, data):
        self._state = self._state.send_for_approval(self, data)

    def approve(self, data):
        self._state = self._state.approve(self, data)

    def reject(self, data):
        self._state = self._state.reject(self, data)

    def publish(self, data):
        self._state = self._state.publish(self, data)

    def apply(self, action, role, data):
        if action not in self.allowed_events:
            raise TransitionNotAllowed(self.status, action)
        check_role(role, ACTION_ROLES[action])
        fields = ACTION_FIELDS.get(action, set())
        require(not data.model_fields_set - fields - {"comment"},
                "Переданы лишние поля")
        for field, value in data.model_dump(include=fields).items():
            require(value is not None, f"Не заполнено поле {field}")

        events = {
            "review": self.review,
            "reject_by_criteria": self.reject_by_criteria,
            "return_for_revision": self.return_for_revision,
            "reject_limit": self.reject_limit,
            "send_for_check": self.send_for_check,
            "recall": self.recall,
            "resubmit": self.resubmit,
            "expire_revision": self.expire_revision,
            "text_check": self.text_check,
            "legal_check": self.legal_check,
            "reject_legal": self.reject_legal,
            "send_for_approval": self.send_for_approval,
            "approve": self.approve,
            "reject": self.reject,
            "publish": self.publish,
        }
        changes = events[action](data) or {}
        changes["status"] = self.status
        return changes
