"""User and group administration (administrators only)."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from folianto import accounts
from folianto.api.v1.deps import AdminUser, Db
from folianto.api.v1.schemas import GroupIn, GroupOut, UserCreate, UserOut, UserUpdate, problems
from folianto.models import Group, User

router = APIRouter(tags=["administration"])

NOT_FOUND = problems(404)
CONFLICT = problems(409)
NOT_FOUND_OR_CONFLICT = problems(404, 409)


async def groups_by_id(db: Db, ids: list[int]) -> list[Group]:
    groups = list((await db.scalars(select(Group).where(Group.id.in_(ids)))).all())
    if len(groups) != len(set(ids)):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "unknown group")
    return groups


async def get_or_404[T](db: Db, model: type[T], id_: int) -> T:
    obj = await db.get(model, id_)
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{model.__name__.lower()} not found")
    return obj


@router.get("/users")
async def list_users(_: AdminUser, db: Db) -> list[UserOut]:
    users = await db.scalars(select(User).order_by(User.username))
    return [UserOut.model_validate(user) for user in users]


@router.post("/users", status_code=status.HTTP_201_CREATED, responses=CONFLICT)
async def create_user(body: UserCreate, _: AdminUser, db: Db) -> UserOut:
    groups = await groups_by_id(db, body.group_ids)
    try:
        user = await accounts.create_user(
            db,
            body.username,
            body.password,
            body.display_name,
            is_admin=body.is_admin,
            groups=groups,
        )
    except accounts.AccountError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    await db.commit()
    return UserOut.model_validate(user)


@router.patch("/users/{user_id}", responses=NOT_FOUND_OR_CONFLICT)
async def update_user(user_id: int, body: UserUpdate, admin: AdminUser, db: Db) -> UserOut:
    user = await get_or_404(db, User, user_id)
    if user.id == admin.id and (body.is_admin is False or body.is_active is False):
        raise HTTPException(status.HTTP_409_CONFLICT, "you cannot demote or disable yourself")
    if body.display_name is not None:
        user.display_name = body.display_name
    if body.is_admin is not None:
        user.is_admin = body.is_admin
    if body.is_active is not None:
        await accounts.set_active(db, user, body.is_active)
    if body.oauth_login is not None:
        user.oauth_login = body.oauth_login
        if not body.oauth_login:
            user.oauth_identity = None
    if body.group_ids is not None:
        user.groups = await groups_by_id(db, body.group_ids)
    if body.password is not None:
        if user.source != "local":
            raise HTTPException(
                status.HTTP_409_CONFLICT, "the password is managed by the directory"
            )
        await accounts.set_password(
            db, user, body.password, revoke_tokens=body.revoke_tokens is not False
        )
    await db.commit()
    return UserOut.model_validate(user)


@router.delete(
    "/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND_OR_CONFLICT
)
async def delete_user(user_id: int, admin: AdminUser, db: Db) -> None:
    user = await get_or_404(db, User, user_id)
    if user.id == admin.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "you cannot delete yourself")
    await db.delete(user)
    await db.commit()


@router.get("/groups")
async def list_groups(_: AdminUser, db: Db) -> list[GroupOut]:
    groups = await db.scalars(select(Group).order_by(Group.name))
    return [GroupOut.model_validate(group) for group in groups]


@router.post("/groups", status_code=status.HTTP_201_CREATED, responses=CONFLICT)
async def create_group(body: GroupIn, _: AdminUser, db: Db) -> GroupOut:
    if await db.scalar(select(Group).where(Group.name == body.name)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"group {body.name!r} already exists")
    group = Group(name=body.name, description=body.description)
    db.add(group)
    await db.commit()
    return GroupOut.model_validate(group)


@router.put("/groups/{group_id}", responses=NOT_FOUND_OR_CONFLICT)
async def update_group(group_id: int, body: GroupIn, _: AdminUser, db: Db) -> GroupOut:
    group = await get_or_404(db, Group, group_id)
    duplicate = await db.scalar(select(Group).where(Group.name == body.name))
    if duplicate is not None and duplicate.id != group.id:
        raise HTTPException(status.HTTP_409_CONFLICT, f"group {body.name!r} already exists")
    group.name, group.description = body.name, body.description
    await db.commit()
    return GroupOut.model_validate(group)


@router.delete("/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
async def delete_group(group_id: int, _: AdminUser, db: Db) -> None:
    await db.delete(await get_or_404(db, Group, group_id))
    await db.commit()
